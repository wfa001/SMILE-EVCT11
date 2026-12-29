"""Read-only account discovery and stable wallbox bindings, independent of HA."""
from __future__ import annotations


def serial(value):
    return value.strip().upper() if isinstance(value, str) and value.strip() else None


def parse_devices(documents):
    """Deduplicate nested/standalone chargers; never choose a first inverter."""
    candidates, standalone, models, names, observed = {}, {}, {}, {}, set()

    def remember_name(box, sn):
        if 'nickName' in box and isinstance(box['nickName'], str):
            name = box['nickName'].strip()
            if len(name) <= 128 and all(char.isprintable() for char in name):
                names.setdefault(sn, set()).add(name or None)
    for document in documents:
        if not isinstance(document, dict):
            raise ValueError('invalid_devices')
        systems = document.get('ess')
        others = document.get('others', [])
        if not isinstance(systems, list) or not isinstance(others, list):
            raise ValueError('invalid_devices')
        site_systems = {serial(s.get('sysSn')) for s in systems if isinstance(s, dict)} - {None}
        for system in systems:
            if not isinstance(system, dict):
                raise ValueError('invalid_devices')
            inverter = serial(system.get('sysSn'))
            chargers = system.get('evChargers', [])
            if not isinstance(chargers, list):
                raise ValueError('invalid_devices')
            for box in chargers:
                sn = serial(box.get('sysSn')) if isinstance(box, dict) else None
                if not sn:
                    raise ValueError('invalid_devices')
                observed.add(sn)
                remember_name(box, sn)
                candidates.setdefault(sn, set())
                if inverter:
                    candidates[sn].add(inverter)
                if isinstance(box.get('model'), str):
                    models[sn] = box['model']
        for box in others:
            if not isinstance(box, dict) or box.get('type') != 'EvCharger':
                continue
            sn = serial(box.get('sysSn'))
            if not sn:
                raise ValueError('invalid_devices')
            observed.add(sn)
            remember_name(box, sn)
            if isinstance(box.get('model'), str):
                models[sn] = box['model']
            # Standalone copies do not override a nested association.
            candidates.setdefault(sn, set())
            standalone.setdefault(sn, set()).update(site_systems)
    found, ambiguous = {}, {}
    for sn in sorted(observed):
        nested = candidates.get(sn, set())
        options = sorted(nested or standalone.get(sn, set()))
        record = {'model': models.get(sn, 'AlphaESS Wallbox')}
        if sn in names:
            record['portal_name'] = next(iter(names[sn])) if len(names[sn]) == 1 else None
        if len(nested) == 1:
            found[sn] = {**record, 'system_serial': options[0]}
        else:
            ambiguous[sn] = options
    return {'found': found, 'ambiguous': ambiguous, 'models': models}


async def discover(api):
    sites = await api._async_get('/internal/v1/sites',
        params={'snTypes': 'residential,commercial'}, step='account site list', supplemental=True)
    if not isinstance(sites, list):
        raise ValueError('invalid_sites')
    remember = getattr(getattr(api, 'history', None), 'add_private_context', None)
    if remember:
        remember(sites)
    documents, seen = [], set()
    for site in sites:
        site_id = site.get('id') if isinstance(site, dict) else None
        if not isinstance(site_id, str) or not site_id or not all(c.isalnum() or c in '_-' for c in site_id):
            raise ValueError('invalid_sites')
        if site_id in seen:
            continue
        seen.add(site_id)
        reply = await api._async_get(f'/internal/v1/sites/{site_id}/devices',
                                    step='account site devices', supplemental=True)
        if not isinstance(reply, dict):
            raise ValueError('invalid_devices')
        if remember:
            remember(reply)
        documents.append(reply)
    result = parse_devices(documents)
    if api.history:
        api.history.record('bridge', event='account_discovery', sites=len(seen),
                           wallboxes=len(result['found']), ambiguous=len(result['ambiguous']))
    return result


def merge_bindings(data, found, *, legacy_choice=None):
    """Keep old identity prefixes; retain missing devices rather than deleting."""
    stored = data.get('wallboxes', {})
    result = {sn: {**record, 'missing': True} for sn, record in stored.items()}
    if not stored and data.get('system_serial'):
        old = serial(data.get('wallbox_serial'))
        if old is None:
            same = [sn for sn, row in found.items() if row['system_serial'] == serial(data['system_serial'])]
            old = legacy_choice or (same[0] if len(same) == 1 else next(iter(found)) if len(found) == 1 else None)
            if old is None:
                raise ValueError('legacy_choice_required')
        result[old] = {'system_serial': serial(data['system_serial']),
                       'identity': data.get('identity_prefix', data['system_serial']), 'missing': True}
    for sn, row in found.items():
        result[sn] = {**result.get(sn, {}), **row,
                      'identity': result.get(sn, {}).get('identity', sn), 'missing': False}
    identities = [row['identity'] for row in result.values()]
    if len(identities) != len(set(identities)):
        raise ValueError('duplicate_identity')
    return result


def coordinators(root):
    return list(getattr(root, 'account_coordinators', {}).values()) or [root]


def resolve_assignments(result, overrides):
    """Use explicit choices only while their candidate association remains valid."""
    found = dict(result['found'])
    ambiguous = dict(result['ambiguous'])
    for sn, inverter in overrides.items():
        if sn in ambiguous and inverter in ambiguous[sn]:
            found[sn] = {'system_serial': inverter,
                         'model': result['models'].get(sn, 'AlphaESS Wallbox')}
            del ambiguous[sn]
    return {**result, 'found': found, 'ambiguous': ambiguous}


def exclude_owned(bindings, entries, entry_id):
    """Do not move another existing entry's wallbox into this account entry."""
    owned = set()
    for other in entries:
        if other.entry_id != entry_id:
            owned.update(other.data.get('wallboxes', {}))
            if sn := serial(other.data.get('wallbox_serial')):
                owned.add(sn)
            elif not other.data.get('wallboxes'):
                owned.update(sn for sn, row in bindings.items()
                             if row['system_serial'] == serial(other.data.get('system_serial')))
    return {sn: row for sn, row in bindings.items() if sn not in owned}
