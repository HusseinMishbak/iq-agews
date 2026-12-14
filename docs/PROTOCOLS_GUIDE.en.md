# Action protocols: operating guide

[العربية](PROTOCOLS_GUIDE.md)

**Status: Draft for discussion – not approved.** Generated from `config/protocols.json` by `python3 protocols_guide.py`. Do not edit by hand.

## General rules

- A "Warning" level or higher becomes official only when Activation confirmation committee confirms it within 48 hours for "Warning" and 24 hours for "Alert". Rejection withdraws the open actions.
- Levels are cumulative: at "Alert", the "Watch" and "Warning" actions open too if they are not already open.
- Deadlines are counted in hours from the time the level is issued.
- An action that needs funding runs only with pre-arranged financing. No funding source has been agreed yet.

## Agricultural drought

**Status: Draft for signature – not approved.**

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Put the agencies concerned on standby and review the agricultural plan | Ministry of Agriculture | Ministry of Water Resources | 168 | No | Each agency confirms it received the alert |
| Publish guidance on planting dates and tolerant varieties | Ministry of Agriculture – Agricultural Extension | Ministry of Agriculture – Agrometeorological Centre | 168 | No | Level returns to normal, or harvest begins |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Ration supplementary irrigation and give drinking water priority | Ministry of Water Resources | Ministry of Agriculture, Governorate crisis cell | 72 | No | Level drops below 'Warning', or Ministry of Water Resources decision |
| Prepare livestock feed in advance | Ministry of Agriculture | Ministry of Agriculture – Veterinary Directorate | 168 | Yes, source not set | Preparation complete, or level drops before distribution |
| Release the finance agreed in advance | Ministry of Agriculture | FAO – technical support and anticipatory finance | 72 | Yes, source not set | Agreed amount used up or level drops |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Activate the full protocol and inform the crisis centre | National Centre for Crisis and Disaster Management | Ministry of Agriculture, Governorate crisis cell | 24 | No | Committee decides to stand down |
| Early cash transfers to the most vulnerable households through existing registers | Ministry of Labour and Social Affairs – Social Protection Network | FAO – technical support and anticipatory finance, Governorate crisis cell | 336 | Yes, source not set | Planned payments complete, or committee decision |
| Feed distribution and veterinary vaccination | Ministry of Agriculture – Veterinary Directorate | Ministry of Agriculture | 168 | Yes, source not set | Planned quantities complete, or committee decision |

**After the hazard ends:**

- Post-activation review: what was done, when, and the effect observed
- Review the thresholds if the alert was false or late

### Responsibility matrix (RACI)

R carries out, A is the one accountable agency, C is consulted, I is informed.

| Stage | R | A | C | I |
|---|---|---|---|---|
| Detect exceedance and issue level | IQ-AgEWS system operator (interim until a national body is named) | Ministry of Agriculture – Agrometeorological Centre | Iraqi Meteorological Organization and Seismology | Activation confirmation committee |
| Verify data and field context | Ministry of Agriculture – Agrometeorological Centre, Ministry of Agriculture – Agricultural Extension | Ministry of Agriculture | Ministry of Water Resources, Iraqi Meteorological Organization and Seismology, FAO – technical support and anticipatory finance | Activation confirmation committee |
| Confirm the level officially or reject it | Activation confirmation committee | Activation confirmation committee | Ministry of Agriculture, Ministry of Water Resources, National Centre for Crisis and Disaster Management | Governorate crisis cell |
| Activate actions and assign agencies | Ministry of Agriculture, Ministry of Water Resources | Activation confirmation committee | National Centre for Crisis and Disaster Management | Governorate crisis cell, FAO – technical support and anticipatory finance |
| Release the finance agreed in advance | Ministry of Agriculture | Ministry of Agriculture | FAO – technical support and anticipatory finance | Activation confirmation committee |
| Inform farmers and livestock keepers | Ministry of Agriculture – Agricultural Extension | Ministry of Agriculture | Ministry of Agriculture – Agrometeorological Centre | Governorate crisis cell |
| Monitor execution and deadlines | IQ-AgEWS system operator (interim until a national body is named) | National Centre for Crisis and Disaster Management | Ministry of Agriculture | Activation confirmation committee |
| Stand down | Activation confirmation committee | Activation confirmation committee | Ministry of Agriculture, Ministry of Water Resources | Governorate crisis cell, National Centre for Crisis and Disaster Management, FAO – technical support and anticipatory finance |
| After-action review | Ministry of Agriculture, IQ-AgEWS system operator (interim until a national body is named) | Activation confirmation committee | Ministry of Water Resources, FAO – technical support and anticipatory finance, Ministry of Agriculture – Agricultural Extension | National Centre for Crisis and Disaster Management |

## Heatwaves and heat stress

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Advise moving irrigation and field work to early morning and evening | Ministry of Agriculture – Agricultural Extension | Iraqi Meteorological Organization and Seismology | 24 | No | — |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Shade and ventilate barns and secure drinking water for animals | Ministry of Agriculture – Veterinary Directorate | Governorate crisis cell | 24 | No | — |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Stop field work at peak hours and protect agricultural workers | Governorate crisis cell | Ministry of Agriculture – Agricultural Extension, National Centre for Crisis and Disaster Management | 12 | No | — |
| Cool barns and increase drinking water for animals | Ministry of Agriculture – Veterinary Directorate | Governorate crisis cell | 12 | No | — |

**After the hazard ends:**

- Count animal deaths and crop damage

## Dust storms

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Follow the bulletins and postpone spraying | Ministry of Agriculture – Agricultural Extension | Iraqi Meteorological Organization and Seismology | 24 | No | — |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Protect greenhouses and equipment and postpone harvesting | Ministry of Agriculture – Agricultural Extension | Governorate crisis cell | 12 | No | — |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Protect agricultural workers, shelter animals and cover drinking water and feed | Ministry of Agriculture – Agricultural Extension | Ministry of Agriculture – Veterinary Directorate, Ministry of Environment | 6 | No | — |

**After the hazard ends:**

- Count damage to greenhouses and crops

## Floods on agricultural land

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Monitor water levels and embankments | Ministry of Water Resources | Governorate crisis cell | 24 | No | — |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Harvest early where possible and move feed to higher ground | Ministry of Agriculture – Agricultural Extension | Governorate crisis cell | 48 | No | — |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Move animals and reinforce embankments with the crisis centre | National Centre for Crisis and Disaster Management | Ministry of Water Resources, Ministry of Agriculture – Veterinary Directorate, Governorate crisis cell | 12 | No | — |

**After the hazard ends:**

- Count flooded land and losses
- Inspect embankments after the water recedes

## Irrigation water salinity

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Increase measurement at monitoring points | Ministry of Water Resources | Ministry of Environment | 72 | No | — |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Adjust water releases and direct irrigation | Ministry of Water Resources | Ministry of Agriculture | 72 | No | — |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Protect fish and buffalo in the marshes and secure alternative water | Ministry of Agriculture – Veterinary Directorate | Ministry of Water Resources, Governorate crisis cell | 48 | Yes, source not set | — |

**After the hazard ends:**

- Measure soil salinity after the episode ends

## Plant pests and diseases

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Intensive field survey | Ministry of Agriculture – Plant Protection Directorate | Ministry of Agriculture – Agricultural Extension | 72 | No | — |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Prepare pesticides and teams and advise farmers | Ministry of Agriculture – Plant Protection Directorate | Ministry of Agriculture – Agricultural Extension | 72 | No | — |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Wide control campaign | Ministry of Agriculture – Plant Protection Directorate | FAO – technical support and anticipatory finance, Governorate crisis cell | 48 | Yes, source not set | — |

**After the hazard ends:**

- Post-control survey to measure effectiveness

## Animal diseases (veterinary)

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Strengthen veterinary surveillance | Ministry of Agriculture – Veterinary Directorate | — | 72 | No | — |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Vaccination campaigns and movement restrictions | Ministry of Agriculture – Veterinary Directorate | Governorate crisis cell | 48 | Yes, source not set | — |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Isolate outbreaks and strengthen border control | Ministry of Agriculture – Veterinary Directorate | National Centre for Crisis and Disaster Management | 24 | No | — |

**After the hazard ends:**

- Final epidemiological report and EMA-i+ update

## Frost

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Advise farmers to irrigate lightly before the frost night and cover nurseries and vegetables | Ministry of Agriculture – Agricultural Extension | Ministry of Agriculture – Agrometeorological Centre | 24 | No | — |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Prepare orchard protection (smoke, irrigation, covers) and postpone nitrogen fertiliser | Ministry of Agriculture – Agricultural Extension | Governorate crisis cell | 24 | No | — |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Emergency protection of orchards and greenhouses and preparation to count damage in flowering fields | Ministry of Agriculture | Ministry of Agriculture – Agricultural Extension, Governorate crisis cell | 12 | No | — |

**After the hazard ends:**

- Survey frost damage in fields and orchards after 3–5 days (blackened tissue, sterile heads)

## Livestock heat stress

### Watch level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Advise herders to provide shade and cool water and to move grazing to morning and evening | Ministry of Agriculture – Veterinary Directorate | Ministry of Agriculture – Agricultural Extension | 24 | No | — |

### Warning level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Cool barns (misting, ventilation) and reduce milking and transport at peak hours | Ministry of Agriculture – Veterinary Directorate | Governorate crisis cell | 24 | No | — |

### Alert level

| Action | Lead | Support | Deadline (hours) | Needs funding | Done when |
|---|---|---|---|---|---|
| Stop daytime animal transport and distribute emergency water and feed in affected areas | Ministry of Agriculture – Veterinary Directorate | Governorate crisis cell, National Centre for Crisis and Disaster Management | 12 | Yes, source not set | — |

**After the hazard ends:**

- Count deaths and the fall in milk production during the heatwave

## Agencies

- `fao`: FAO – technical support and anticipatory finance
- `gov_cell`: Governorate crisis cell
- `meteo`: Iraqi Meteorological Organization and Seismology
- `moa`: Ministry of Agriculture
- `moa_agromet`: Ministry of Agriculture – Agrometeorological Centre
- `moa_ext`: Ministry of Agriculture – Agricultural Extension
- `moa_ppd`: Ministry of Agriculture – Plant Protection Directorate
- `moa_vet`: Ministry of Agriculture – Veterinary Directorate
- `moe`: Ministry of Environment
- `molsa`: Ministry of Labour and Social Affairs – Social Protection Network
- `mowr`: Ministry of Water Resources
- `ncmc`: National Centre for Crisis and Disaster Management
