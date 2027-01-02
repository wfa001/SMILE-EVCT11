"""Bounded portal exploration and journaled, single-field, unloaded G2T trials."""
from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timedelta, timezone
from math import isfinite
from zoneinfo import ZoneInfo

from .portal_energy import model_catalog_shape


class CheckStopped(Exception):
    """A precondition changed; no further trial is permitted."""


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def trial_plan(box):
    """Only returned, established settings; never invent an API field or command."""
    if not isinstance(box, dict) or box.get('model') != 'SMILE-G3-EVCT11/S':
        return []
    settings = box.get('g2T')
    if (not isinstance(settings, dict) or 'g1T' in box
            or settings.get('powerShareRole') != 'STANDALONE'):
        return []
    result = []
    periods = settings.get('timePeriods')
    if isinstance(periods, list) and len(periods) == 3 and all(isinstance(p, dict) for p in periods):
        active = sum(p.get('isEnable') is True for p in periods)
        for i, p in enumerate(periods):
            prefix = ('g2T', 'timePeriods', i)
            if type(p.get('isEnable')) is bool and (not p['isEnable'] or active > 1):
                result.append((prefix + ('isEnable',), not p['isEnable']))
            # Compare ECO modes without creating/deleting a current field.
            if type(p.get('chargeMode')) is int and p['chargeMode'] in (1, 2, 3):
                result.append((prefix + ('chargeMode',), 2 if p['chargeMode'] != 2 else 1))
            current = p.get('chargeCurrent')
            if (p.get('chargeMode') == 4 and type(current) in (int, float)
                    and 6 <= current <= 16 and isfinite(current) and int(current) == current):
                result.append((prefix + ('chargeCurrent',), int(current) - 1 if current > 6 else 7))
    if (box.get('phase') == 'three' and type(settings.get('obcPhase')) is int
            and settings['obcPhase'] in (1, 3) and settings.get('smartMode') is False):
        result.append((('g2T', 'obcPhase'), 3 if settings['obcPhase'] == 1 else 1))
    if settings.get('isSupportGunLineSelfLock') is True and type(settings.get('gunLineSelfLockEnable')) is bool:
        result.append((('g2T', 'gunLineSelfLockEnable'), not settings['gunLineSelfLockEnable']))
    current = settings.get('chargeCurrent')
    if (settings.get('chargeMode') == 4 and type(current) in (int, float)
            and 6 <= current <= 16 and isfinite(current) and int(current) == current):
        result.append((('g2T', 'chargeCurrent'), int(current) - 1 if current > 6 else 7))
    if (settings.get('chargeStrategy') == 0 and settings.get('smartMode') is False
            and type(settings.get('chargeMode')) is int and settings['chargeMode'] in (1, 2, 3)):
        result.append((('g2T', 'chargeMode'), 2 if settings['chargeMode'] != 2 else 1))
    return result[:12]


def changed_box(original, path, value):
    target = copy.deepcopy(original)
    item = target
    for key in path[:-1]:
        item = item[key]
    item[path[-1]] = value
    return target


class AutomaticDiagnostics:
    """A report is observation, never a promise of physical execution."""

    def __init__(self, api, observer, store, notify, *, sleep=asyncio.sleep, now=None, home_timezone=None):
        self.api, self.observer, self.store, self.notify = api, observer, store, notify
        self.sleep = sleep
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.home_timezone = home_timezone
        self._read_auth_failed = False
        self.task = None
        self.journal = None
        self.cancel_requested = False
        self.report = {'state': 'not_started', 'steps': [], 'restoration': 'not_needed'}

    def publish(self):
        self.observer.automatic_checks[self.api._wallbox_serial] = copy.deepcopy(self.report)
        try:
            self.api.history.record('bridge', event='automatic_check_progress', report=self.report)
            self.notify(self.report)
        except Exception:
            pass  # A presentation error must never interrupt rollback.

    async def load(self):
        self.journal = await self.store.async_load()
        if self.journal:
            self.report.update(state='recovery_required', restoration='not_confirmed')
            self.publish()
        return bool(self.journal)

    def start(self, create_task, *, recovery_only=False):
        """Reserve the task before scheduling, including before its first tick."""
        if self.task is None and not self.observer._test_running and not self.observer._stopped:
            self.task = create_task(self.run(recovery_only=recovery_only))
        return self.task

    async def stop(self):
        self.cancel_requested = True
        if self.task and self.task is not asyncio.current_task():
            task = self.task
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            finally:
                # Cancellation may arrive before run() executes its first line.
                if self.task is task and task.done():
                    self.task = None

    async def get(self, suffix, *, params=None, step='configuration'):
        path = (f'/internal/v1/ess/{self.api._system_serial}' if suffix == 'configuration'
                else f'/internal/v1/ev-charger/{self.api._wallbox_serial}{suffix}')
        try:
            return await self.api._async_get(path, params=params,
                step=f'automatic check {step}', supplemental=True)
        except Exception as err:
            await self.request_failed(err)
            raise

    async def request_failed(self, err):
        if getattr(err, 'status', None) == 401:
            self._read_auth_failed = True
        if getattr(err, 'status', None) == 429:
            self.observer._optional_pause_until = self.observer._clock() + 900
            self.observer._next_sample = self.observer._optional_pause_until
            if self.journal:
                self.journal['not_before'] = (self.now() + timedelta(seconds=900)).isoformat()
                await self.save()

    async def configuration(self, *, active=False):
        if self.api._binding_missing:
            raise CheckStopped('binding_missing')
        config = await self.get('configuration')
        box = self.api._find_wallbox_data(config, self.api._wallbox_serial)
        if not box or box.get('sn') != self.api._wallbox_serial:
            raise CheckStopped('binding_changed')
        if active and (not isinstance(config, dict) or config.get('basic', {}).get('sysSn') != self.api._system_serial
                       or config.get('evCharger') != [box] or not trial_plan(box)):
            raise CheckStopped('active_layout_not_verified')
        return config, copy.deepcopy(box)

    async def unloaded(self):
        if self.api._binding_missing:
            raise CheckStopped('binding_missing')
        status = await self.get('/real-status', step='status')
        try:
            age = (self.now() - datetime.fromisoformat(status['statusTs'].replace('Z', '+00:00'))).total_seconds()
        except (KeyError, TypeError, ValueError, AttributeError):
            raise CheckStopped('status_timestamp_not_confirmed') from None
        if (status.get('status') != 'NotInsertedGun' or status.get('gunIsLock') is not False
                or type(status.get('power')) not in (int, float) or status['power'] != 0
                or not 0 <= age <= 30):
            raise CheckStopped('vehicle_or_status_not_safe_for_trial')

    async def save(self):
        await self.store.async_save(copy.deepcopy(self.journal))

    async def patch(self, box):
        # Shield an in-flight write: wait for its bounded HTTP outcome before rollback.
        task = asyncio.create_task(self.api._async_authenticated_patch(
            f'/internal/v1/ess/{self.api._system_serial}', {'evCharger': [box]},
            step='automatic diagnostic setting', track_feedback=False))
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            try:
                await task
            except Exception as err:
                await self.request_failed(err)
            raise
        except Exception as err:
            await self.request_failed(err)
            raise

    async def readback(self, expected, other):
        for _ in range(8):
            await self.sleep(2)
            await self.unloaded()
            _, box = await self.configuration(active=True)
            if box == expected:
                return
            if box != other:
                raise CheckStopped('external_change_or_unexpected_normalization')
        raise CheckStopped('readback_not_confirmed')

    def valid_journal(self):
        j = self.journal
        if (not isinstance(j, dict) or j.get('format') != 1
                or j.get('wallbox_serial') != self.api._wallbox_serial
                or j.get('system_serial') != self.api._system_serial):
            return False
        original, target = j.get('original'), j.get('target')
        if not isinstance(original, dict) or original.get('sn') != self.api._wallbox_serial:
            return False
        return any(changed_box(original, path, value) == target for path, value in trial_plan(original))

    async def recover(self):
        if not self.journal:
            return
        self.report['restoration'] = 'checking'
        self.publish()
        if not self.valid_journal():
            raise CheckStopped('invalid_recovery_journal')
        if (self._read_auth_failed
                or getattr(self.api._account_parent, '_authentication_error', None) is not None):
            raise CheckStopped('authentication_paused_recovery_pending')
        not_before = self.journal.get('not_before')
        if not_before and self.now() < datetime.fromisoformat(not_before):
            raise CheckStopped('portal_rate_limit_recovery_pending')
        original, target = self.journal['original'], self.journal['target']
        await self.unloaded()
        await self.sleep(2)
        await self.unloaded()
        _, current = await self.configuration(active=True)
        if current == target:
            # Never overwrite concurrent changes, even in unrelated wallbox fields.
            await self.patch(original)
            await self.readback(original, target)
        elif current == original:
            age = (self.now() - datetime.fromisoformat(self.journal['started_at'])).total_seconds()
            if not self.journal.get('target_seen') and not self.journal.get('rejected') and age < 120:
                raise CheckStopped('pending_write_original_not_yet_conclusive')
            await self.readback(original, target)
        else:
            raise CheckStopped('external_change_no_automatic_overwrite')
        # Retain the in-memory backup too if durable deletion fails. A later
        # press must reconcile the old journal, rather than starting new trials.
        await self.store.async_save(None)
        self.journal = None
        self.report['restoration'] = 'original_read_back'
        self.publish()

    async def reads(self):
        _, box = await self.configuration()
        details = await self.get('', step='details')
        if not isinstance(details, dict) or details.get('sn') != self.api._wallbox_serial or details.get('sysSn') != self.api._system_serial:
            raise CheckStopped('details_binding_not_confirmed')
        date_context = self.observer.energy_date_context(self.api._wallbox_serial)
        today = date_context['request_params']['endDate']
        year, month = today[:4], today[:7]
        # Fixed, APK/H5-backed GET resources and bounded date ranges. HOUR is
        # an explicitly experimental enum, never a guessed write command.
        probes = [('/real-status', None, 'status'), ('/charge-strategy', None, 'charge_strategy'),
                  ('/advanced-strategy', None, 'advanced_strategy'),
                  ('/energy', date_context['request_params'], 'energy_day'),
                  ('/energy', {'dimension': 'DAY', 'startDate': month + '-01', 'endDate': today}, 'energy_month'),
                  ('/energy', {'dimension': 'MONTH', 'startDate': year + '-01-01', 'endDate': today}, 'energy_year'),
                  ('/energy', {'dimension': 'YEAR', 'startDate': str(int(year)-2) + '-01-01', 'endDate': today}, 'energy_years'),
                  ('/energy', {'dimension': 'HOUR', 'startDate': today, 'endDate': today}, 'energy_hour_experimental')]
        zone = date_context['timezone'] or self.home_timezone
        if zone:
            start = datetime.fromisoformat(today).replace(tzinfo=ZoneInfo(zone))
            end = (datetime.fromisoformat(today) + timedelta(days=1)).replace(tzinfo=ZoneInfo(zone)) - timedelta(seconds=1)
            iso = lambda value: value.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
            probes.append(('/power', {'beginDateTime': iso(start), 'endDateTime': iso(end), 'interval': 5}, 'power'))
        else:
            self.report['steps'].append({'test': 'power', 'result': 'skipped_timezone_not_confirmed'})
        for suffix, params, label in probes:
            if self.cancel_requested:
                raise CheckStopped('cancelled')
            await self.sleep(2)
            try:
                payload = await self.get(suffix, params=params, step=label)
                self.report['steps'].append({'test': label, 'kind': 'read', 'result': 'received',
                    'schema_keys': sorted(payload)[:40] if isinstance(payload, dict) else None,
                    'interpretation': 'response_received_not_hardware_capability'})
            except Exception as err:
                self.report['steps'].append({'test': label, 'kind': 'read', 'result': 'failed',
                                             'http_status': getattr(err, 'status', None), 'error_type': type(err).__name__})
                if getattr(err, 'status', None) in (401, 429):
                    raise
            self.publish()
        previous = self.observer._model_checks.get(self.api._wallbox_serial, {})
        if (previous.get('system_serial') != self.api._system_serial
                or self.observer._clock() - previous.get('attempt_monotonic', float('-inf')) >= 3600):
            row = {'system_serial': self.api._system_serial, 'attempted_at': _stamp(),
                   'attempt_monotonic': self.observer._clock(), 'result': 'collecting'}
            self.observer._model_checks[self.api._wallbox_serial] = row
            try:
                payload = await self.api._async_get('/support-hub/charging/pile/match',
                    params={'sysSn': self.api._system_serial, 'chargingPileSn': self.api._wallbox_serial},
                    step='diagnostic wallbox model catalog', supplemental=True)
                shape = model_catalog_shape(payload)
                row.update(result='received' if shape['schema_matches_app'] else 'unexpected_schema',
                           response=payload, validation=shape, observed_at=_stamp())
                self.report['steps'].append({'test': 'model_catalog', 'result': row['result'],
                                             'interpretation': 'catalog_only_not_control_permission'})
            except Exception as err:
                row.update(result='failed', http_status=getattr(err, 'status', None))
                self.report['steps'].append({'test': 'model_catalog', 'result': 'failed',
                                             'http_status': getattr(err, 'status', None), 'error_type': type(err).__name__})
                await self.request_failed(err)
                if getattr(err, 'status', None) in (401, 429):
                    raise
            finally:
                if row['result'] == 'collecting':
                    row['result'] = 'interrupted'
        else:
            self.report['steps'].append({'test': 'model_catalog', 'result': 'skipped_hourly_limit'})
        self.publish()
        return box

    async def trial(self, original, path, value):
        if self.cancel_requested:
            raise CheckStopped('cancelled')
        await self.unloaded()
        _, current = await self.configuration(active=True)
        if current != original:
            raise CheckStopped('external_change_before_trial')
        target = changed_box(original, path, value)
        self.journal = {'format': 1, 'wallbox_serial': self.api._wallbox_serial,
            'system_serial': self.api._system_serial, 'original': original, 'target': target,
            'started_at': self.now().isoformat(), 'target_seen': False}
        try:
            await self.save()  # No write unless the rollback journal is durable.
        except Exception:
            self.journal = None  # No remote write was attempted.
            raise
        row = {'test': '.'.join(map(str, path)), 'kind': 'reversible_setting', 'result': 'running'}
        self.report['steps'].append(row)
        self.report['restoration'] = 'pending'
        self.publish()
        try:
            await self.patch(target)
            await self.readback(target, original)
            self.journal['target_seen'] = True
            await self.save()
            row['result'] = 'target_read_back'
        except BaseException as err:
            row.update(result='not_confirmed', error_type=type(err).__name__)
            if getattr(err, 'status', None) in (400, 403, 404, 422):
                self.journal['rejected'] = True
                await self.save()
            raise
        finally:
            # This bounded cleanup also runs on cancellation and failed readback.
            async with asyncio.timeout(60):
                await self.recover()
        row['result'] = 'target_and_original_read_back'

    async def run(self, *, recovery_only=False):
        if ((self.task is not None and self.task is not asyncio.current_task())
                or self.observer._test_running or self.observer._stopped):
            if self.task is asyncio.current_task():
                self.task = None
            return
        self.task = asyncio.current_task()
        self.cancel_requested = False
        self._read_auth_failed = False
        self.observer._test_running = True
        self.api._automatic_test_active = True
        self.api._automatic_test_epoch = getattr(self.api, '_automatic_test_epoch', 0) + 1
        self.report = {'state': 'running', 'started_at': _stamp(), 'steps': [],
                       'restoration': 'pending' if self.journal else 'not_needed',
                       'scope': 'bounded_reads_and_returned_single_g2t_fields_no_charging_commands',
                       'excluded': ['start_stop_without_vehicle_not_execution_test', 'reset_firmware_unbind',
                                    'installation_limits_permissions', 'strategy_switch_and_unreported_fields',
                                    'unknown_commands_or_paths', 'g1t_or_shared_active_writes']}
        self.publish()
        try:
            async with asyncio.timeout(480):
                async with self.api._settings_write_lock, self.api._command_lock:
                    if not self.api.history.enabled and not self.journal:
                        raise CheckStopped('recording_disabled')
                    if getattr(self.api._account_parent, '_authentication_error', None) is not None:
                        raise CheckStopped('authentication_paused')
                    if self.observer._running is not None or self.observer._model_probe is not None:
                        raise CheckStopped('optional_read_in_progress_try_later')
                    if self.observer._clock() < self.observer._optional_pause_until:
                        raise CheckStopped('portal_rate_limit_pause')
                    if self.journal:
                        await self.recover()
                    if not recovery_only:
                        await self.reads()
                        try:
                            await self.unloaded()
                            await self.sleep(2)
                            await self.unloaded()
                            _, original = await self.configuration(active=True)
                        except CheckStopped as err:
                            self.report['active_tests'] = str(err)
                        else:
                            for path, value in trial_plan(original):
                                await self.sleep(3)
                                await self.trial(original, path, value)
                    self.report['state'] = 'completed'
        except BaseException as err:
            self.report.update(state='recovery_required' if self.journal else 'stopped',
                               reason=str(err) if isinstance(err, CheckStopped) else type(err).__name__)
            if getattr(err, 'status', None) == 429:
                self.observer._optional_pause_until = self.observer._clock() + 900
                self.observer._next_sample = self.observer._optional_pause_until
            if self.journal:
                self.report['restoration'] = 'not_confirmed'
        finally:
            self.api._automatic_test_epoch += 1
            self.api._automatic_test_active = False
            self.observer._test_running = False
            self.task = None
            self.report['finished_at'] = _stamp()
            self.publish()
