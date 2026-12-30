# Location

**Experimental and off by default.** Turn on **Vehicle location** under **Configure** to get a **Location** device tracker for the car. While it is off, Home Assistant keeps no position for the car: the tracker is removed and the position is dropped from every update, including **Raw condition data**. Entries set up before this option existed keep their tracker until you turn it off.

**S05 and S07.** The S05 reports its GPS position over MQTT. The S07 (`TLV`) reports it in its REST condition, so the tracker updates with each poll, and with **Keep a live MQTT connection** on it also moves with each live push (about every 30 seconds while the car is awake). Confirmed on an Australian S07, where it can still flick between Home and Away while parked, or stay unknown when the car sends no GPS fix; untested on a real S05. The E07 (`SDA-MQTT`) does not report location, so it has no tracker or option. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).

A reading that would mean travelling faster than 300 km/h is held back for one update, since the cloud occasionally sends a position tens of kilometres off; if the next reading agrees, it's accepted.

The tracker shows the car's zone (for example **Home**) or **Away**, with altitude, heading, satellite count, GPS time and whether location sharing is on as attributes. Speed is a separate **Speed** sensor. On the S07 it comes from the live MQTT `vehicleSpeed` signal, so it needs **Keep a live MQTT connection** on. It updates with each push, about every 30 seconds, so it's a rough guide rather than a speedometer. It goes unknown five minutes after the live pushes stop, and comes back with the next one.

## Parked address

**Off by default, because it sends the car's position to a third party.** Turn on **Look up parked address** under **Configure**, with **Vehicle location** on too, to get a **Parked address** sensor. S05 and S07 only. Confirmed on an S07, not yet tried on an S05.

- **Inside one of your Home Assistant zones** it shows the zone's name, such as Home. Nothing is sent anywhere.
- **Anywhere else** it shows the street address, such as "25 Martin Place, Sydney, 2000". The parts are attributes: house number, road, suburb, city, postcode and country.
- **It only updates once the car is parked and off.** It keeps the last parked address during a drive and after a restart.
- **It shows unknown if the lookup fails**, rather than the previous address, and tries again after 5 minutes or at the next update after that.

**Parked since.** The `parked_since` attribute is when the car was switched off after its last drive.

- It is set when Home Assistant sees the change: usually within about 30 seconds with **Keep a live MQTT connection** on, otherwise at the next poll.
- Every drive starts a new time, even back to the same place. Switching the car on without driving, or using remote climate, doesn't.
- It is blank while driving, until the first drive after you turn the option on, and when the car parked while Home Assistant was off.

The address is the nearest one on the map to a GPS position, so it can be a neighbour's.

### Privacy

The address comes from [OpenStreetMap's Nominatim service](https://nominatim.org/), run by the OpenStreetMap Foundation.

- **What is sent:** the parked latitude and longitude, and the name of this integration. Like any web request, it also shows your home's internet address. No VIN, plate, account or car name is sent.
- **When:** once each time the car parks and switches off outside your zones, and again if its reported position then moves by more than 30 metres, at most once a minute. Never while the car is on. Add a zone for a place you don't want sent.
- **What is kept:** Home Assistant keeps the address in its history like any other sensor. To avoid that, exclude the sensor from the [recorder](https://www.home-assistant.io/integrations/recorder/).
- **Turning it off:** turn off either option and the sensor is removed and lookups stop. History already recorded stays until Home Assistant clears it.

What OpenStreetMap does with requests is in the [OpenStreetMap Foundation's privacy policy](https://osmfoundation.org/wiki/Privacy_Policy).

## Location sharing

The car has to share its location. If it reports sharing as off, Home Assistant raises a repair.

- **S07:** turn location sharing on in the car's privacy settings. No QR code is needed, and the repair clears on the next refresh.
- **S05:** the head unit shares location only after you allow it under **Privacy → Location permission**. That screen shows a QR code. Paste the QR URL, or the bare `qrCode` value, into the repair, into **Location permission QR URL** under **Configure** (shown only on an S05 while sharing is off), or into the `deepal.authorize_qr` service (pass `qr_code`, and `entry_id` when more than one Deepal vehicle is set up). The URL is used once and is not saved. No control PIN is required.

The tracker stays unavailable until sharing is on and the car has reported a position.
