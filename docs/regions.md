# Supported regions

The full country list below (which countries exist, and which of the six clusters each
one is homed on) was read directly from Changan's own `intl-app-auth/api/country/register-list/v2`
endpoint - called once per cluster, with no account or login required - and cross-checked
against the official app binary. That confirms the *country belongs to that cluster*;
it does **not** confirm login actually succeeds for an account registered there, which is
a separate thing this integration has only verified for the four countries below.

* **Confirmed working:** Australia, Israel, Portugal, and the United Kingdom.
* **Belgium:** [danperks/ha-deepal](https://github.com/danperks/ha-deepal) reports Belgium working on the same European cluster this integration uses - Netherlands-delivered vehicles are often registered under Belgium (`BE`) rather than the Netherlands, and a Dutch-dealer account that gets "Account not registered" logging in under the Netherlands can succeed under Belgium instead. It has not been confirmed through this integration yet.
* **Spain:** the Spanish community integration [manuelem1984/dec_deepal](https://github.com/manuelem1984/dec_deepal) reports Spain working with an S05 on the same European cluster this integration uses. It has not been confirmed through this integration yet.
* **Added but unverified, European cluster:** Albania, Austria, Bosnia and Herzegovina, Bulgaria, Croatia, Cyprus, Czechia, Denmark, Estonia, Finland, France, Germany, Greece, Hungary, Iceland, Ireland, Italy, Latvia, Lithuania, Luxembourg, Malta, Montenegro, the Netherlands, North Macedonia, Norway, Poland, Romania, Serbia, Slovakia, Slovenia, Sweden, Switzerland and Turkey. Norway (`NO`, +47) was first ported from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT); the other 22 were added once the register-list call above confirmed they're on the same cluster.
* **Added but unverified, Singapore cluster:** Cambodia, Hong Kong, Indonesia, Laos, Macau, Malaysia, Mongolia, Nepal, New Zealand, Pakistan, the Philippines, Singapore, Sri Lanka, Thailand and Vietnam (assumed to share Australia's Singapore cluster; confirmed to share its register-list, not its login).
* **Added but unverified, Mexican cluster:** Brazil, Chile, Colombia, Costa Rica, Ecuador, Mexico and Peru. First ported from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT), who note that whether Changan actually accepts an account from these countries is still up to their backend; the register-list call confirmed all seven (their list omitted Ecuador) and the two host URLs.
* **Added but unverified, Gulf cluster:** Bahrain, Egypt, Iraq, Jordan, Kuwait, Oman, Qatar and the United Arab Emirates. This cluster isn't in any other Deepal integration we know of - found entirely from the register-list call and the app binary.
* **Added but unverified, Saudi Arabia:** Saudi Arabia has its own cluster, separate from the Gulf one above - also found from the register-list call.
* **Added but unverified, CIS cluster:** Armenia, Azerbaijan, Belarus, Kazakhstan, Kyrgyzstan, Moldova, Russia, Tajikistan and Uzbekistan. This cluster's register-list advertises mobile/SMS login only (no email option), unlike every other cluster - login may behave differently here even once the cluster itself works.

If login fails for a region, the account may be homed on a different cluster: please open an issue with the country and the diagnostics file.
