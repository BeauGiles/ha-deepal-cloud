# Engineering menu code

> [!CAUTION]
> **Unofficial, community research, at your own risk.** The `deepal.get_engineering_code` service returns the daily code for the head unit's hidden engineering (service) menu. That menu is meant for service technicians. Changing settings there can turn off features or safety systems, cause faults, leave the car unusable, or affect your warranty. Don't use it while driving. The authors are not responsible for any damage, injury, loss or other consequences.

The code is worked out in Home Assistant from the car's VIN and the date in China (the head unit runs on China time). Nothing is sent to the car or the cloud. The method is community reverse-engineered, from [vladpopovv/deepal-s07-code-generator](https://github.com/vladpopovv/deepal-s07-code-generator) and [safeboxever/deepal_engineer_code](https://github.com/safeboxever/deepal_engineer_code). It is not from Changan or Deepal, and is only reported to work on head-unit firmware up to 3.0.

Run it from **Developer Tools → Actions**. The response has today's and tomorrow's codes: try `code` first, then the `alternatives`, then tomorrow's. Pass `date` (`YYYY-MM-DD`) for another day, and `entry_id` when more than one Deepal vehicle is set up.
