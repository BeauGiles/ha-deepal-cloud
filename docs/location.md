# Location

**Experimental and off by default.** Turn on **Vehicle location** under **Configure** to get a **Location** device tracker for the car. While it is off, Home Assistant keeps no position for the car: the tracker is removed and the position is dropped from every update, including **Raw condition data**. Entries set up before this option existed keep their tracker until you turn it off.

**S05 and S07.** The S05 reports its GPS position over MQTT. The S07 (`TLV`) reports it in its REST condition, so the tracker updates with each poll, and with **Keep a live MQTT connection** on it also moves with each live push (about every 30 seconds while the car is awake). Confirmed on an Australian S07, where it can still flick between Home and Away while parked, or stay unknown when the car sends no GPS fix; untested on a real S05. The E07 (`SDA-MQTT`) does not report location, so it has no tracker or option. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).

A reading that would mean travelling faster than 300 km/h is held back for one update, since the cloud occasionally sends a position tens of kilometres off; if the next reading agrees, it's accepted.

The tracker shows the car's zone (for example **Home**) or **Away**, with altitude, heading, satellite count, GPS time and whether location sharing is on as attributes. Speed is a separate **Speed** sensor. On the S07 it comes from the live MQTT `vehicleSpeed` signal, so it needs **Keep a live MQTT connection** on. It updates with each push, about every 30 seconds, so it's a rough guide rather than a speedometer. It goes unknown five minutes after the live pushes stop, and comes back with the next one. The integration does not look up a street address, because that would send the car's position to a third-party service. If you want one, a reverse-geocoding integration such as [Places](https://github.com/custom-components/places) can read this tracker.

**Location sharing.** The car has to share its location. If it reports sharing as off, Home Assistant raises a repair.

- **S07:** turn location sharing on in the car's privacy settings. No QR code is needed, and the repair clears on the next refresh.
- **S05:** the head unit shares location only after you allow it under **Privacy → Location permission**. That screen shows a QR code. Paste the QR URL, or the bare `qrCode` value, into the repair, into **Location permission QR URL** under **Configure** (shown only on an S05 while sharing is off), or into the `deepal.authorize_qr` service (pass `qr_code`, and `entry_id` when more than one Deepal vehicle is set up). The URL is used once and is not saved. No control PIN is required.

The tracker stays unavailable until sharing is on and the car has reported a position.
