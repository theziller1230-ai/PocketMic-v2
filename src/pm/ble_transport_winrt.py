"""WinRT-based BLE transport: RC003 discovery and the ATVV GATT connection.

Windows-only, and NOT exercised against real hardware in this candidate (no
device pairing/control happens in this repository or its tests - see the
project's hard boundary against operating real devices). Importing this
module never fails without the optional ``winrt-Windows.*`` packages
installed; only calling its async functions does, with a clear error.

Dependency closure (XRBM-024): ``discover_candidates()``'s
``find_all_async_aqs_filter()`` call returns a
``Windows.Foundation.IAsyncOperation``, and iterating the resulting
``DeviceInformationCollection`` uses a ``Windows.Foundation.Collections``
``IIterator`` - both projections are exact ``3.2.1`` pins in
requirements.txt and PyInstaller hidden imports even though this module
never imports either module by name (see ``_import_winrt()``, which
imports both explicitly purely to turn a missing pin into this module's own
``WinRTUnavailableError`` instead of a raw ``ModuleNotFoundError`` from
inside an awaited coroutine).

WinRT call surface (fixed after XRBM-014 review RETRY P1 #1, and again after
review round 2 P1 #2 - see XRBM-014's independent review): every
call below is written to match the locked ``winrt-Windows.*==3.2.1``
Python projection's actual signatures rather than the earlier,
deterministically-wrong drafts:

- Discovery uses ``BluetoothLEDevice.get_device_selector_from_pairing_state(True)``
  (a synchronous static method on ``BluetoothLEDevice``, not
  ``GattDeviceService``) passed to
  ``DeviceInformation.find_all_async_aqs_filter(selector)`` (the locked
  3.2.1 stubs expose the AQS-filtered overload under this distinct method
  name, not as a second positional argument on the no-arg
  ``find_all_async()``). This is the fix for round 2 P1 #2: the previous
  draft got a ``DeviceInformation.id`` from
  ``GattDeviceService.get_device_selector_from_uuid()``, which enumerates
  GATT *service-instance* paths - a different WinRT ID domain from the BLE
  *device* ID ``BluetoothLEDevice.from_id_async()`` requires. Every
  ``DeviceInformation.id`` this module ever calls ``from_id_async`` with now
  comes exclusively from the paired-BLE-device selector.
- After ``from_id_async`` opens the device, ``connect()`` still calls
  ``get_gatt_services_for_uuid_async`` for the ATVV voice service UUID and
  raises if it is absent - this is the "verify the ATVV service after
  opening" half of the same fix: a device that happens to answer
  ``from_id_async`` but does not expose the ATVV service is rejected here,
  not assumed compatible just because discovery found it.
- Every GATT UUID is converted to ``uuid.UUID`` before being passed to
  ``get_gatt_services_for_uuid_async``/``get_characteristics_for_uuid_async``
  - the projection requires a real ``uuid.UUID``, not a string.
- ``write_value_with_result_async`` returns a ``GattWriteResult`` object;
  its ``.status`` attribute is compared to ``GattCommunicationStatus``, not
  the result object itself.
- Notification subscriptions are tracked by the ``EventRegistrationToken``
  that ``add_value_changed``/``add_connection_status_changed`` return, and
  cleanup calls ``remove_value_changed``/``remove_connection_status_changed``
  with that exact token - not with the original callback.
- ``close()`` writes the CCCD value back to ``NONE`` on both subscribed
  characteristics, removes both notification handlers and the connection-
  status handler by token, then closes the ``GattDeviceService`` and the
  ``BluetoothLEDevice`` (both implement ``IClosable``).
- ``BluetoothLEDevice.add_connection_status_changed`` is wired so a real
  disconnect is observed and reported via ``on_disconnected`` instead of the
  session silently waiting forever - see connection_supervisor.py for how
  app.py turns that into a reconnect.

These signatures are believed correct against the locked wheel's ``.pyi``
stubs per the review's own citation, but remain UNVERIFIED against a live
WinRT runtime and real hardware - flagged as a real 待核验 item in
this package's top-level README.md "Known gaps" section. tests/test_ble_transport_contract.py
exercises this module's call shape (method names, argument types, token
plumbing) against an in-repo fake WinRT projection that mimics the same
signatures, so at least internal consistency is covered by an automated,
cross-platform test - not a substitute for real-hardware verification, but
not nothing either.

Threading/blocking (XRBM-014 review RETRY P1 #4 / P2 audio threading): the
notification callbacks WinRT invokes (``_handle_control_notification``,
``_handle_audio_notification``) do nothing but a non-blocking, bounded,
drop-oldest-on-full queue push. A single dedicated worker thread (not the
thread WinRT invoked the callback on) pulls from that queue, decodes ATVV
audio/control frames through the (single-threaded-by-design)
``atvv_session.ATVVSession``, and forwards results to ``on_pcm_frame``/
``on_control_event``. Queued items are tagged with a per-``connect()``
generation counter; the worker drops any item whose generation doesn't
match the current one, so audio/control events queued by a previous,
already-torn-down session can never be processed after a reconnect.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, List, Optional

from . import identity

_logger = logging.getLogger(__name__)


class WinRTUnavailableError(Exception):
    """Raised when the optional winrt Bluetooth packages are not installed."""


@dataclass(frozen=True)
class WinRTModules:
    """Everything ble_transport_winrt.py needs from the winrt packages,
    grouped so tests can inject an in-memory fake implementing the same
    call shape instead of requiring the real packages to be installed.
    """

    bluetooth_le_device: Any
    bluetooth_connection_status: Any
    gatt_communication_status: Any
    cccd_value: Any
    device_information: Any
    data_writer_factory: Callable[[], Any]
    data_reader_factory: Callable[[Any], Any]
    bluetooth_cache_mode: Any


def _import_winrt() -> WinRTModules:
    try:
        from winrt.windows.devices.bluetooth import (
            BluetoothCacheMode,
            BluetoothConnectionStatus,
            BluetoothLEDevice,
        )
        from winrt.windows.devices.bluetooth.genericattributeprofile import (
            GattClientCharacteristicConfigurationDescriptorValue,
            GattCommunicationStatus,
        )
        from winrt.windows.devices.enumeration import DeviceInformation
        from winrt.windows.storage.streams import DataReader, DataWriter

        # XRBM-024: not referenced by name anywhere below - discovered only
        # when a real WinRT call is awaited (DeviceInformation.find_all_
        # async_aqs_filter() returns a Windows.Foundation.IAsyncOperation;
        # iterating its result uses a Windows.Foundation.Collections
        # IIterator) - so importing them here, up front, turns a missing
        # projection into this function's clean WinRTUnavailableError
        # instead of a raw ModuleNotFoundError surfacing deep inside an
        # awaited coroutine (see requirements.txt's XRBM-024 comment for the
        # exact red evidence this closes).
        import winrt.windows.foundation  # noqa: F401
        import winrt.windows.foundation.collections  # noqa: F401
    except ImportError as exc:  # pragma: no cover - exercised only on Windows
        raise WinRTUnavailableError(
            "winrt Bluetooth packages are not installed; install "
            "requirements.txt inside a Windows virtual environment"
        ) from exc
    return WinRTModules(
        bluetooth_le_device=BluetoothLEDevice,
        bluetooth_connection_status=BluetoothConnectionStatus,
        gatt_communication_status=GattCommunicationStatus,
        cccd_value=GattClientCharacteristicConfigurationDescriptorValue,
        device_information=DeviceInformation,
        data_writer_factory=DataWriter,
        data_reader_factory=DataReader.from_buffer,
        bluetooth_cache_mode=BluetoothCacheMode,
    )


async def discover_candidates(
    winrt: Optional[WinRTModules] = None,
    *, with_device_keys: bool = False,
) -> List[identity.RC003Candidate]:
    """Enumerate currently-paired BLE devices.

    Each returned candidate's ``handle`` is the WinRT ``DeviceInformation``
    object needed to connect; nothing about the device is persisted here.

    Uses ``BluetoothLEDevice.get_device_selector_from_pairing_state(True)``
    (XRBM-018, fixing XRBM-014 review round 2 P1 #2) so every
    ``DeviceInformation.id`` returned here is a genuine BLE-device-domain ID
    - the only kind ``BluetoothLEDevice.from_id_async()`` in ``connect()``
    below is ever called with. Identity here is otherwise by exact
    advertised/paired name only (see identity.py); there is no HID VID/PID
    signal available at the BLE layer (unlike raw_input_windows.py, which
    filters by a real VID/PID-bearing device path).
    """

    winrt = winrt or _import_winrt()

    selector = winrt.bluetooth_le_device.get_device_selector_from_pairing_state(True)
    if with_device_keys:
        devices = await winrt.device_information.find_all_async_aqs_filter_and_additional_properties(
            selector, ["System.Devices.Aep.ContainerId"])
    else:
        devices = await winrt.device_information.find_all_async_aqs_filter(selector)

    candidates: List[identity.RC003Candidate] = []
    unique_device_ids = set()
    duplicate_device_id_entries = 0
    missing_device_ids = 0
    for info in devices:
        name = getattr(info, "name", "") or ""
        device_id = getattr(info, "id", "") or ""
        if device_id:
            normalized_device_id = str(device_id).casefold()
            if normalized_device_id in unique_device_ids:
                duplicate_device_id_entries += 1
            else:
                unique_device_ids.add(normalized_device_id)
        else:
            missing_device_ids += 1
        key = ""
        if with_device_keys:
            from . import remote_selection
            try:
                key = remote_selection.candidate_key(info)
            except (remote_selection.SelectionError, OSError, TypeError, ValueError):
                pass
        candidates.append(identity.RC003Candidate(
            name=name, hardware_match=False, handle=info, device_key=key))

    _logger.info(
        "paired BLE discovery: total=%d unique_device_ids=%d "
        "duplicate_device_id_entries=%d missing_device_ids=%d",
        len(candidates),
        len(unique_device_ids),
        duplicate_device_id_entries,
        missing_device_ids,
    )
    return candidates





















