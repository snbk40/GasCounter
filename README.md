# GasCounter

A Home Assistant integration that turns the pulses of a gas meter into gas usage (kWh), live power (kW), gas volume (m³) and gas cost.

It works with any entity that counts the meter's pulses. That can be a `counter` helper, a `sensor` (for example from ESPHome's `pulse_meter`/`pulse_counter` total, or a Shelly input counter), an `input_number` or a `number`.

## Sensors

| Sensor | Unit | Description |
|---|---|---|
| Gas used from pulse counter | kWh | Accumulated energy: pulses × m³ per pulse × kWh per m³. Can be added to the Energy dashboard. |
| Live power | kW | Current gas power, worked out from the time between the last two pulses. |
| Gas volume from pulse counter | m³ | Accumulated gas volume. |
| Gas cost from pulse counter | your currency | Accumulated cost: each kWh used × the price per kWh at that time. |
| Gas meter reading from pulse counter | m³ | The reading your gas meter should show: the last manually entered reading plus the gas counted since. Unknown until you enter a reading. |
| Gas volume from manual reading | m³ | Gas used according to your manual readings only: latest entered reading − first entered reading. Independent of the pulse counter. |

## Entering a meter reading

The **Manually enter a meter reading** input box (m³) takes the reading shown on your gas meter. From then on, the *Gas meter reading from pulse counter* sensor counts up from that value with each pulse. Enter a new reading at any time to correct drift, e.g. after missed pulses. The input box shows the last reading you entered.

The *Gas volume from manual reading* sensor is calculated from the entered readings alone (latest − first), so you can compare it with *Gas volume from pulse counter* to see whether pulses are being missed.

Entering a reading doesn't change the pulse-counter totals (gas used, volume, cost).

## Configuration

Go to **Settings → Devices & services → Add integration → GasCounter** and enter:

- **Counter entity**: the entity that counts the meter pulses.
- **Price per kWh of gas**: used for the "Gas cost from pulse counter" sensor.
- **kWh per m³ of gas** (default 11.47): calorific value × conversion factor (Brennwert × Zustandszahl) from your gas bill.
- **m³ of gas per counter pulse** (default 0.01): printed on the meter.

You can change all of these later under **Configure**. A new price or new conversion factors only apply to gas used after the change; totals that are already counted stay the same.

## How it counts

- Every increase of the counter entity is added to the totals.
- The totals are saved, so they survive restarts. Pulses that the counter registered while Home Assistant was stopped are added when it starts again.
- If the counter goes down (it was reset), GasCounter assumes it restarted at 0 and keeps counting from there.
- If the counter becomes unavailable, GasCounter waits, and when it comes back it adds the pulses counted in the meantime.
- **Live power** = energy of the new pulse(s) ÷ time since the previous pulse. Between pulses it decays: if no pulse has arrived for *t* seconds, the power can be at most one pulse per *t*, so it is lowered to that. After 15 minutes without a pulse it drops to 0.

With the defaults, one pulse is 0.01 m³ × 11.47 kWh/m³ = 0.1147 kWh. At 10 kW that's one pulse about every 41 seconds.

## Installation

### HACS (custom repository)

1. In HACS, open the menu → **Custom repositories**, add `https://github.com/snbk40/GasCounter` with the type **Integration**.
2. Install **GasCounter** and restart Home Assistant.

### Manual

Copy `custom_components/gascounter` into your Home Assistant `config/custom_components/` folder and restart Home Assistant.

## Development

The calculation logic is in `custom_components/gascounter/calculator.py` and does not depend on Home Assistant. Run its tests with:

```bash
pytest tests
```
