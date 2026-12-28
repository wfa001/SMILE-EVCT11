"""App device-code evidence, kept separate from API/business error codes.

Source: AlphaESS Android 7.4.6, DeviceHelper.getErrorNameBy (0x20291f8).
See docs/development/APP_DEVICE_CODES.json for reproducible provenance.
The app's setup helper is not proof of a model's live faultCode namespace.
"""
from __future__ import annotations

import re

CATALOG_SOURCE = "alphaess_app_7_4_6_device_helper"
SITE_FAULT_SOURCE = "site_fault_list"

# Manufacturer names are preserved. German descriptions explain the name only;
# they do not diagnose a cause, assign severity or recommend hardware actions.
DEVICE_FAULT_CODES = {
    4: ("Inverter Lost", "Kommunikation mit Wechselrichter fehlt"),
    5: ("Grid Meter Lost", "Kommunikation mit Netzzähler fehlt"),
    6: ("PV Meter Lost", "Kommunikation mit PV-Zähler fehlt"),
    7: ("BMS Lost", "Kommunikation mit Batteriemanagement fehlt"),
    39: ("EVChargerLost", "Kommunikation mit Ladestation fehlt"),
    60002: ("Circuit_Breaker_Open", "Schutzschalter als geöffnet gemeldet"),
    60003: ("Dial_switching_mode_Inconsistence", "Uneinheitliche Betriebsart-/Schalterkonfiguration"),
    60004: ("Slave_Battery_Communication_Lost", "Kommunikation mit Slave-Batterie fehlt"),
    60006: ("Master_Battery_Communication_Lost", "Kommunikation mit Master-Batterie fehlt"),
    60008: ("Multi_Master_error", "Mehrere Master gemeldet"),
    100000: ("Grid_OVP", "Netzspannung zu hoch"),
    100001: ("Grid_UVP", "Netzspannung zu niedrig"),
    100002: ("Grid_OFP", "Netzfrequenz zu hoch"),
    100003: ("Grid_UFP", "Netzfrequenz zu niedrig"),
    100005: ("BUS_OVP1", "Zwischenkreisspannung zu hoch"),
    100007: ("Insulation_fault", "Isolationsfehler gemeldet"),
    100008: ("GFCI_fault", "Fehlerstromschutz meldet Fehler"),
    100010: ("Grid_relay_fault", "Netzrelais meldet Fehler"),
    100011: ("Over_Temperature", "Übertemperatur gemeldet"),
    100012: ("PV_Reverse", "PV-Verpolung gemeldet"),
    100013: ("BAT_Reverse", "Batterie-Verpolung gemeldet"),
    100017: ("MPPT1_OVP", "Spannung an MPPT 1 zu hoch"),
    100021: ("MPPT2_OVP", "Spannung an MPPT 2 zu hoch"),
    100025: ("BAT_OVP", "Batteriespannung zu hoch"),
    100026: ("BAT_UVP", "Batteriespannung zu niedrig"),
    100027: ("Battery_lose", "Batterieverbindung als fehlend gemeldet"),
    100042: ("Output_short", "Kurzschluss am Ausgang gemeldet"),
    100043: ("Output_overload", "Überlast am Ausgang gemeldet"),
    100052: ("Backup_ovp", "Spannung am Backup-Ausgang zu hoch"),
    100211: ("Para_CAN", "CAN-Meldung zum Parallelbetrieb"),
    100213: ("Para_SW_Diff", "Abweichende Software im Parallelbetrieb"),
    100214: ("Para_Module_Fault", "Modulfehler im Parallelbetrieb"),
    100216: ("Para_Multi_Master", "Mehrere Master im Parallelbetrieb gemeldet"),
    200000: ("Relay OTP", "Übertemperatur am Relais gemeldet"),
    200001: ("Output overload", "Überlast am Ausgang gemeldet"),
    200010: ("AC leakage current", "Wechselstrom-Fehlerstrom gemeldet"),
    200011: ("Input terminal OTP", "Übertemperatur am Eingangsanschluss gemeldet"),
    200014: ("Relay abnormal", "Relaiszustand auffällig"),
    200015: ("Ground fault", "Erdungs-/Erdschlussmeldung"),
    200016: ("Reverse phase", "Abweichende Phasenfolge gemeldet"),
}

# Additional pairs actually received together in the regional site-fault API.
# 100004 and 200018 are NOT part of the 40-entry APK helper.
_OBSERVED_SITE_PAIRS = {
    100004: ("Phase_locked_fault", "Störung der Netzsynchronisation"),
    200018: ("Comm failure", "Kommunikationsfehler; betroffene Verbindung nicht angegeben"),
}


def _numeric_code(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,9}", value.strip()):
        return int(value.strip())
    return None


def _name_key(value):
    # Tolerate spelling separators/case only, never fuzzy matching or substrings.
    return " ".join(value.replace("_", " ").split()).casefold() if isinstance(value, str) else None


def device_code_candidate(code):
    """Diagnostic hint only; no assertion about this source or device firmware."""
    row = DEVICE_FAULT_CODES.get(_numeric_code(code))
    if row is None:
        return None
    return {"name": row[0], "source": CATALOG_SOURCE, "verified_for_source": False}


def describe_site_fault(code, title, *, source):
    """Explain matching device code/title pairs, never an API error number alone."""
    result = {"meaning": None, "mapping": "portal_original", "mapping_source": None,
              "catalog_candidate": None}
    if source != SITE_FAULT_SOURCE:
        return result
    number = _numeric_code(code)
    if row := DEVICE_FAULT_CODES.get(number):
        if _name_key(title) == _name_key(row[0]):
            result.update(meaning=row[1], mapping="app_code_title_match", mapping_source=CATALOG_SOURCE)
        else:
            result["catalog_candidate"] = device_code_candidate(code)
    elif row := _OBSERVED_SITE_PAIRS.get(number):
        if _name_key(title) == _name_key(row[0]):
            result.update(meaning=row[1], mapping="observed_portal_code_title_pair",
                          mapping_source="regional_site_fault_observation")
    return result
