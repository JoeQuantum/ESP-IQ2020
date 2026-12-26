## Basic Configuration

This is the starter configuration most people should use. It has a basic set of sensors and you can improve from here. Make sure to put your own API, OTA and WIFI passwords. Change temperature units if needed, and don't forget to [change the GPIO pins](https://github.com/Ylianst/ESP-IQ2020/blob/main/documentation/devices.md) if you are not using a M5Stack. You also need to change the configuration if you have 1 or 2 jets and if the jets have different power levels.

```yaml
esphome:
  name: hot-tub
  friendly_name: Hot Tub
  comment: "Luxury Spa"

esp32:
  board: m5stack-atom
  framework:
    type: arduino

logger:
  baud_rate: 0
  level: ERROR

# Enable Home Assistant API
api:
  encryption:
    key: "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"

ota:
  - platform: esphome
    password: "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password

external_components:
  - source: github://ylianst/esp-iq2020

# Make sure tx/rx pins are correct for your device.
# GPIO26/32 is ok for M5Stack-ATOM + Tail485, look in GitHub devices link for your device.
uart:
  id: SpaConnection
  tx_pin: GPIO26
  rx_pin: GPIO32
  baud_rate: 38400

iq2020:
   uart_id: SpaConnection
   port: 1234

# If using Celsius units on the hot tub remote, replace _f_ with _c_ in the three entries below.
# Feel free to remove any sensor that are not relevant for your hot tub.
sensor:
  - platform: iq2020
  # Temperature
    current_f_temperature:
      name: Current Temperature
    target_f_temperature:
      name: Target Temperature
    outlet_f_temperature:
      name: Heater Outlet
    pcb_f_temperature:
      name: Controller Temperature
    # Power
    power_l1:
      name: Pumps Power
    power_heater:
      name: Controller Power
    power_l2:
      name: Heater Power

switch:
  - platform: iq2020
    name: Lights
    id: lights_switch
    icon: "mdi:lightbulb"
    datapoint: 0
  - platform: iq2020
    name: Spa Lock
    id: spa_lock_switch
    icon: "mdi:lock"
    datapoint: 1
  - platform: iq2020
    name: Temperature Lock
    id: temp_lock_switch
    icon: "mdi:lock"
    datapoint: 2
  - platform: iq2020
    name: Clean Cycle
    id: clean_cycle_switch
    icon: "mdi:vacuum"
    datapoint: 3
  - platform: iq2020
    name: Summer Timer
    id: summer_timer_switch
    icon: "mdi:sun-clock"
    datapoint: 4

fan:
  - platform: iq2020
    name: Jets 1
    id: jets1
    icon: "mdi:turbine"
    datapoint: 0
    speeds: 1
  - platform: iq2020
    name: Jets 2
    id: jets2
    icon: "mdi:turbine"
    datapoint: 1
    speeds: 2

# Set "celsius" to "true" if using celsius units.
climate:
  - platform: iq2020
    name: Temperature
    celsius: false

text_sensor:
  - platform: iq2020
    versionstr:
      name: Version
```

## Full Configuration

NOT RECOMMANDED. Below is an example of a full configuration with most sensors turned on. This configuration is not recommanded for anyone, it's just an example to see what values are possible so you can use to cut & paste into you own configuration. The example below has a lot of ideas for enhancing sensors, using substitutions and more. As always, you are encouraged to adapt this configuration to your own needs. Images of the sensors below.

```yaml
substitutions:
  celcius_farenheit: c
  device: jacuzzi
  device_1: circulation_pump
  device_2: heater
  device_3: lights
  device_4: jets1
  device_5: jets2
  device_6: jets2_low
  sensor_update_frequency: 1s

esphome:
  name: jacuzzi
  friendly_name: Hotspring Envoy 2017
  comment: "Luxury Spa"

esp32:
  board: m5stack-atom
  framework:
    type: arduino

logger:
  baud_rate: 0
  level: ERROR

# Enable Home Assistant API
api:
  encryption:
    key: "xxxxxxxxxxxxxxxxxxxxxxxx"

ota:
  - platform: esphome
    password: "xxxxxxxxxxxxxxxxxxxxxxxx"

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password

  # Enable fallback hotspot (captive portal) in case wifi connection fails
  ap:
    ssid: "${device} Fallback Hotspot"
    password: "1231231231"

captive_portal:

external_components:
  - source: github://ylianst/esp-iq2020
    refresh: 30s

uart:
  id: SpaConnection
  tx_pin: GPIO26
  rx_pin: GPIO32
  baud_rate: 38400

iq2020:
   uart_id: SpaConnection
#   flow_control_pin: GPIO0
   port: 1234
   active:true
   delaystart: 30
   legacy_polling: false
   audio_emulation: false
   ace_emulation: false

# Example configuration entry
web_server:
  port: 80

# Sync time with Home Assistant.
time:
  - platform: homeassistant
    id: homeassistant_time

button:
  - platform: restart
    name: "ESP Restart"
  - platform: iq2020
    # Freshwater Salt only
    name: Salt Test
    datapoint: 0
  - platform: iq2020
    # Freshwater Salt only
    name: Reset Salt Cartridge
    datapoint: 1
  - platform: iq2020
    name: Confirm Salt Level
    datapoint: 2
  - platform: iq2020
    # Reboots the hot tub controller (system reset, command 0273).
    # Can be used to leave service mode.
    name: Reboot Controller
    entity_category: config
    disabled_by_default: true
    datapoint: 3
    
binary_sensor:    
  - platform: status
    name: ESP Status
  - platform: iq2020
    # ACE/Freshwater Salt
    salt_level_confirmed:
      name: Salt Level Confirmed

# If using celsius units on the hot tub remote, replace _f_ with _c_ in the three entries below.
# Feel free to remove any sensor that are not relevent for your hot tub.
sensor:
    #measurement counters
  - platform: iq2020
    current_${celcius_farenheit}_temperature:
      name: Current Temperature
    target_${celcius_farenheit}_temperature:
      name: Target Temperature
    outlet_${celcius_farenheit}_temperature:
      name: Heater Outlet
    pcb_${celcius_farenheit}_temperature:
      name: Controller Temperature
    # ACE/Freshwater Salt
    salt_content:
      name: Salt Level
    # Freshwater Salt only
    salt_days_since_manual_test:
      name: Salt Last Manual Test (Days)
    # Freshwater Salt only
    salt_cartridge_age_days:
      name: Salt Cartridge Age (Days)
    # Freshwater Salt only
    salt_generation_hours:
      name: Salt Generation Hours
    # Freshwater Salt only
    salt_error_code:
      name: Salt Error Code

    #Lifetime counters
    lifetime_runtime:
      name: Lifetime Runtime
      id: jacuzzi_total_runtime
    heater_total_runtime:
      name: Heater Runtime
      id: heater_total_runtime
    circulation_pump_total_runtime:
      name: Circulation Pump Runtime
      id: circulation_pump_total_runtime
    lights_total_runtime:
      name: Lights Runtime
      id: lights_total_runtime      
    jets1_total_runtime:
      name: Jets 1 Runtime
      id: jets1_total_runtime
#      jet1_low_total_runtime:
#      name: Jets 1 Low Runtime
#      id: jets1_low_total_runtime      
    jets2_total_runtime:
      name: Jets 2 Runtime
      id: jets2_total_runtime      
    jet2_low_total_runtime:
      name: Jets 2 Low Runtime
      id: jets2_low_total_runtime      
#    jets3_total_runtime:
#      name: Jets 3 Runtime
#      id: jets3_total_runtime      
    power_on_counter:
      name: Power On Counter

    #Power sensors
    power_l1:
      name: Pumps Power
      id: power_l1
    power_heater:
      name: Controller Power
      id: power_heater
    power_l2:
      name: Heater Power
      id: power_l2
    voltage_l1:
      name: Voltage L1
    voltage_heater:
      name: Voltage Controller
    voltage_l2:
      name: Voltage L2
    current_l1:
      name: Current L1
    current_heater:
      name: Current Controller
    current_l2:
      name: Current L2

    #light sensors      
    logo_lights:
      name: Logo Lights
    buttons:
      name: Buttons
    lights_intensity:
      name: Light Intensity
    lights_underwater_intensity:
      name: Underwater Light Intensity
    lights_bartop_intensity:
      name: Bartop Light Intensity
    lights_pillow_intensity:
      name: Pillow Light Intensity
    lights_exterior_intensity:
      name: Exterior Light Intensity
    lights_underwater_color:
      name: Underwater Light Color
    lights_bartop_color:
      name: Bartop Light Color
    lights_pillow_color:
      name: Pillow Light Color
    lights_exterior_color:
      name: Exterior Light Color

    #network sensors 
  - platform: wifi_signal # Reports the WiFi signal strength/RSSI in dB
    name: "ESP WiFi Signal dB"
    id: wifi_signal_db
    update_interval: 60s
    entity_category: "diagnostic"
  - platform: copy # Reports the WiFi signal strength in %
    source_id: wifi_signal_db
    name: "ESP WiFi Signal Percent"
    filters:
      - lambda: return min(max(2 * (x + 100.0), 0.0), 100.0);
    unit_of_measurement: "Signal %"
    entity_category: "diagnostic"
    device_class: ""

    #esp sensors 
  - platform: uptime
    name: ESP Uptime Sensor
  - platform: internal_temperature
    name: "ESP Internal Temperature"
  - platform: template
    id: esp_memory
    icon: mdi:memory
    name: ESP Free Memory
    lambda: return heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024;
    unit_of_measurement: 'kB'
    state_class: measurement
    entity_category: "diagnostic"

select:
  - platform: iq2020
    name: Audio Source
    id: audio_source
    datapoint: 0

number:
  #jacuzzi audio control
  - platform: iq2020
    name: Volume
    id: audio_volume
    datapoint: 0
  - platform: iq2020
    name: Treble
    id: audio_treble
    datapoint: 1
  - platform: iq2020
    name: Bass
    id: audio_bass
    datapoint: 2
  - platform: iq2020
    name: Balance
    id: audio_balance
    datapoint: 3
  - platform: iq2020
    name: Subwoofer
    id: audio_subwoofer
    datapoint: 4
  #jacuzzi salt control
  - platform: iq2020
    # ACE/Freshwater Salt
    id: salt_power
    name: Salt System Power
    datapoint: 5
  #jacuzzi filter cycles, length in minutes (0 to 360, steps of 30)
  - platform: iq2020
    name: Filter Cycle 1
    id: filter_cycle_1
    unit_of_measurement: min
    datapoint: 11
  - platform: iq2020
    name: Filter Cycle 2
    id: filter_cycle_2
    unit_of_measurement: min
    datapoint: 12

text:
  #audio sensors 
  - platform: iq2020
    name: Song Title
    id: song_title
    datapoint: 0
    mode: text
    value: "Home Assistant"
  - platform: iq2020
    name: Artist Name
    id: artist_name
    datapoint: 1
    mode: text
    value: "Remote Control"
    
switch:
  #jacuzzi control
  - platform: iq2020
    name: Lights
    id: lights_switch
    icon: "mdi:lightbulb"
    datapoint: 0
  - platform: iq2020
    name: Spa Lock
    id: spa_lock_switch
    icon: "mdi:lock"
    datapoint: 1
  - platform: iq2020
    name: Temperature Lock
    id: temp_lock_switch
    icon: "mdi:lock"
    datapoint: 2
  - platform: iq2020
    name: Clean Cycle
    id: clean_cycle_switch
    icon: "mdi:vacuum"
    datapoint: 3
  - platform: iq2020
    name: Summer Timer
    id: summer_timer_switch
    icon: "mdi:sun-clock"
    datapoint: 4
  - platform: iq2020
    # Economy / sleep mode, the moon and star on Hot Spot panels
    name: Economy Mode
    id: econ_switch
    icon: "mdi:weather-night"
    datapoint: 11

fan:
  #jacuzzi jet control
  - platform: iq2020
    name: Jets 1
    id: jets1
    icon: "mdi:turbine"
    datapoint: 0
    speeds: 1
  - platform: iq2020
    name: Jets 2
    id: jets2
    icon: "mdi:turbine"
    datapoint: 1
    speeds: 2

# Set "celsius" to "true" if using celsius units.
climate:
  - platform: iq2020
    name: Temperature
  #  celsius: true

text_sensor:
    #esp sensors 
  - platform: version
    name: "ESP Device Version"
    id: device_esphome_version
    internal: true
    icon: 'mdi:chevron-right'
  - platform: wifi_info
    ip_address:
      name: ESP IP Address
    ssid:
      name: ESP Connected SSID
    mac_address:
      name: ESP Mac Wifi Address
    scan_results:
      name: ESP Latest Scan Results
    dns_address:
      name: ESP DNS Address

    #jacuzzi sensors 
  - platform: iq2020
    versionstr:
      name: Version
    # Freshwater Salt only
    salt_module_status:
      name: Salt Module Status
    # Freshwater Salt only
    salt_level_friendly:
      name: Salt Level Friendly
  - platform: template
    id: total_runtime_$device
    name: "Total Runtime_$device"
    update_interval: $sensor_update_frequency
    icon: "mdi:timer-sand"
    lambda: |-
      int seconds = round(id(${device}_total_runtime).state);
      int days = seconds / (24 * 3600);
      seconds = seconds % (24 * 3600);
      int hours = seconds / 3600;
      seconds = seconds % 3600;
      int minutes = seconds / 60;
      seconds = seconds % 60;
      std::string result;
      if (days) result += std::to_string(days) + " days, ";
      if (hours) result += std::to_string(hours) + ":";
      if (minutes) result += std::to_string(minutes) + ":";
      result += std::to_string(seconds);
      return result;
  - platform: template
    id: total_runtime_$device_1
    name: "Total Runtime_$device_1"
    update_interval: $sensor_update_frequency
    icon: "mdi:timer-sand"
    lambda: |-
      int seconds = round(id(${device_1}_total_runtime).state);
      int days = seconds / (24 * 3600);
      seconds = seconds % (24 * 3600);
      int hours = seconds / 3600;
      seconds = seconds % 3600;
      int minutes = seconds / 60;
      seconds = seconds % 60;
      std::string result;
      if (days) result += std::to_string(days) + " days, ";
      if (hours) result += std::to_string(hours) + ":";
      if (minutes) result += std::to_string(minutes) + ":";
      result += std::to_string(seconds);
      return result;
  - platform: template
    id: total_runtime_$device_2
    name: "Total Runtime_$device_2"
    update_interval: $sensor_update_frequency
    icon: "mdi:timer-sand"
    lambda: |-
      int seconds = round(id(${device_2}_total_runtime).state);
      int days = seconds / (24 * 3600);
      seconds = seconds % (24 * 3600);
      int hours = seconds / 3600;
      seconds = seconds % 3600;
      int minutes = seconds / 60;
      seconds = seconds % 60;
      std::string result;
      if (days) result += std::to_string(days) + " days, ";
      if (hours) result += std::to_string(hours) + ":";
      if (minutes) result += std::to_string(minutes) + ":";
      result += std::to_string(seconds);
      return result;
  - platform: template
    id: total_runtime_$device_3
    name: "Total Runtime_$device_3"
    update_interval: $sensor_update_frequency
    icon: "mdi:timer-sand"
    lambda: |-
      int seconds = round(id(${device_3}_total_runtime).state);
      int days = seconds / (24 * 3600);
      seconds = seconds % (24 * 3600);
      int hours = seconds / 3600;
      seconds = seconds % 3600;
      int minutes = seconds / 60;
      seconds = seconds % 60;
      std::string result;
      if (days) result += std::to_string(days) + " days, ";
      if (hours) result += std::to_string(hours) + ":";
      if (minutes) result += std::to_string(minutes) + ":";
      result += std::to_string(seconds);
      return result;
  - platform: template
    id: total_runtime_$device_4
    name: "Total Runtime_$device_4"
    update_interval: $sensor_update_frequency
    icon: "mdi:timer-sand"
    lambda: |-
      int seconds = round(id(${device_4}_total_runtime).state);
      int days = seconds / (24 * 3600);
      seconds = seconds % (24 * 3600);
      int hours = seconds / 3600;
      seconds = seconds % 3600;
      int minutes = seconds / 60;
      seconds = seconds % 60;
      std::string result;
      if (days) result += std::to_string(days) + " days, ";
      if (hours) result += std::to_string(hours) + ":";
      if (minutes) result += std::to_string(minutes) + ":";
      result += std::to_string(seconds);
      return result;
  - platform: template
    id: total_runtime_$device_5
    name: "Total Runtime_$device_5"
    update_interval: $sensor_update_frequency
    icon: "mdi:timer-sand"
    lambda: |-
      int seconds = round(id(${device_5}_total_runtime).state);
      int days = seconds / (24 * 3600);
      seconds = seconds % (24 * 3600);
      int hours = seconds / 3600;
      seconds = seconds % 3600;
      int minutes = seconds / 60;
      seconds = seconds % 60;
      std::string result;
      if (days) result += std::to_string(days) + " days, ";
      if (hours) result += std::to_string(hours) + ":";
      if (minutes) result += std::to_string(minutes) + ":";
      result += std::to_string(seconds);
      return result;
  - platform: template
    id: total_runtime_$device_6
    name: "Total Runtime_$device_6"
    update_interval: $sensor_update_frequency
    icon: "mdi:timer-sand"
    lambda: |-
      int seconds = round(id(${device_6}_total_runtime).state);
      int days = seconds / (24 * 3600);
      seconds = seconds % (24 * 3600);
      int hours = seconds / 3600;
      seconds = seconds % 3600;
      int minutes = seconds / 60;
      seconds = seconds % 60;
      std::string result;
      if (days) result += std::to_string(days) + " days, ";
      if (hours) result += std::to_string(hours) + ":";
      if (minutes) result += std::to_string(minutes) + ":";
      result += std::to_string(seconds);
      return result;
```

![image](https://github.com/Ylianst/ESP-IQ2020/assets/1319013/a9e5ae66-2a6f-4c07-8f1f-cb7c52e3e7d9)

![image](https://github.com/Ylianst/ESP-IQ2020/assets/1319013/546b25bf-d984-46ab-9516-90899fe588a2)

![image](https://github.com/Ylianst/ESP-IQ2020/assets/1319013/c5b25972-1409-4477-964a-1dc21645407e)

![image](https://github.com/Ylianst/ESP-IQ2020/assets/1319013/1561b409-8329-48f7-a581-f6841265b1d5)

## Validated controls and optional platforms

The platform datapoint ranges are: number 0–12, switch 0–11, select 0–5,
text 0–1, button 0–3, and fan **0–2** (Jets 1–3). Fans support one or two speeds.
Fan datapoint 3 is rejected: the former arithmetic route aliases salt boost and
is not a supported fourth-jet command. Configure only jets present on the spa;
accepting a datapoint does not establish hardware support on every model.

Button datapoint 3 sends the IQ2020 system reset command once. It restarts the
spa controller, while ESPHome continues running. Omit this optional button
unless you need it. The example keeps the entity disabled in Home Assistant
until you enable it manually. Passive mode prevents transmission.

On supporting boards, numbers 11 and 12 set filter lengths in 30-minute steps
from 0 to 360 minutes. Writing either requires a known companion length. Switch
11 controls economy mode.

The optional `maximum` on a number caps writes to that control. Omit it or set
it to 0 to use the native range. A Salt Power request of 8 with `maximum: 5`
sends 5. A request of 0 still sends 0. The cap also applies to audio, lighting
and filter controls. Filter caps must be multiples of 30 minutes. The driver
rejects fractional or out-of-range requests before applying a cap. A cap
does not change the value reported by the controller.

Salt Power (datapoint 5) accepts 0–10. The separate ACE Status control
(datapoint 6) accepts 0–7. The driver sends zero through the FreshWater
or legacy ACE route according to the observed module. Both routes have packet tests. A [live test on a Hot Spring Aria](https://github.com/Ylianst/ESP-IQ2020/pull/136#issuecomment-8056684149)
confirmed that the reported setting held at zero until restored to one.

`text_sensor.versionstr` is optional. RTC/status-only text configurations can omit
it; startup polling skips unavailable version configuration and retains the
existing ten-attempt fallback when a version sensor is configured. Any configured
IQ measurement can trigger IQ discovery, including a pH-only configuration.
Inactive mode and the startup delay do not consume discovery attempts for queries
that were never transmitted.

`sensor.salt_power` is a read-only reported output level from salt-module replies.
Physical salt modules confirm output through a module reply or controller status.
A controller request or a local echo cannot confirm output. The Boost binary
sensor also follows module replies. In emulation mode the component itself
applies requests for the emulated address.

The read-only sensor does not require a number platform. To control
output, use `number` datapoint 5. This level is not salt concentration or cartridge
condition.

When troubleshooting a setting that returns to 1, check which component
revision the device is running. The `numberAction` debug line records a request,
including any retries. Check the reported state of number datapoint 5 after
the next poll to see whether the setting held. Changing the YAML minimum
cannot make firmware that rejects zero send the command.

```yaml
sensor:
  - platform: iq2020
    salt_power:
      name: Salt Reported Output
    iq_hoursleft:
      name: IQ Remaining Hours
text_sensor:
  - platform: iq2020
    rtc_datetime:
      name: Spa Local Clock
```

## Command acknowledgement and retry behavior

Controls use controller reports rather than optimistic number/select publication.
A changed report updates the displayed actual value while preserving a different,
newer requested value. A reply with no echoed value does not identify which
request succeeded and cannot be used to publish the latest requested value.

Switches and absolute numbers allow up to three retries at least 200 ms apart.
A new request replaces the pending target and retry budget for that control.
Relative light steps require fresh status feedback and allow three retries
before the five-second deadline.

Audio Source keeps the existing labels `iPOD`, `TV`, `Aux` and `Bluetooth`.
The driver sends a source change once. If the controller has yet to report
the requested source, the driver asks for audio status up to three times
within five seconds. An acknowledgement without a source leaves the displayed
label unchanged. A matching report or switching to passive mode ends the checks.

The default climate control range matches the controller commands. With
`celsius: false`, the range is 80–104 °F (60–104 °F with CoolZone). With
`celsius: true`, it is 26–40 °C (15.5–40 °C with CoolZone). Match this setting
to the controller display. A custom `visual` override can still change the
range shown in Home Assistant.

Temperature deltas wait for actual status readback before a queued target is sent.
A bare ACK only requests an earlier poll, so duplicate/delayed ACKs cannot overwrite
a newer target. There are at most two further readback-driven delta attempts and a
15-second overall request deadline. Invalid targets and requests while inactive are rejected; disabling active
mode discards queued commands so reenabling it does not replay old user actions.

## Communication diagnostics

Merge the fields you want into the existing IQ2020 entries. They are optional.
The `connected` sensor still reports TCP relay clients. Adding diagnostics alone
does not send any queries.

```yaml
iq2020:
  diagnostic_update_interval: 30s
  iq_poll_interval: 4min
  iq_stale_timeout: 5min

# Required only for iq_last_response. Reuse an existing time source if present.
time:
  - platform: homeassistant

sensor:
  - platform: iq2020
    controller_response_age:
      name: Spa Controller Response Age
    iq_response_age:
      name: FreshWater IQ Response Age
    checksum_errors:
      name: Spa Bus Checksum Errors
    controller_timeouts:
      name: Spa Controller Timeouts
    iq_routine_polls:
      name: FreshWater IQ Routine Polls
    iq_consecutive_failures:
      name: FreshWater IQ Consecutive Failures
    iq_recovery_attempts:
      name: FreshWater IQ Recovery Attempts
    iq_recoveries:
      name: FreshWater IQ Recoveries

text_sensor:
  - platform: iq2020
    iq_last_response:
      name: FreshWater IQ Last Response
    firmware_revision:
      name: IQ2020 Firmware Revision

binary_sensor:
  - platform: iq2020
    controller_connected:
      name: Spa Controller Connected
    iq_connected:
      name: FreshWater IQ Connected
```

`diagnostic_update_interval` controls how often the component publishes response
ages and checks the counters for changes. It accepts ESPHome durations from
`1s` to `24h` and defaults to `5s`. A `30s` interval produces one sixth as many
scheduled age updates. Connectivity indicators still update every five seconds.
Polling, timeout detection and IQ recovery run independently of reporting.

Ages remain unknown
until the first valid reply, then show whole seconds since the last reply.
They saturate after about 49.7 days of silence. Each connection indicator stays
off until its first reply and turns off again after the interval below.

| Indicator | Reply that refreshes it | Silence interval |
| --- | --- | --- |
| `controller_connected` | Controller status `02 55` or `02 56` | Three polling intervals (195 seconds by default) |
| `iq_connected` | FreshWater IQ status `23 D1` | `iq_stale_timeout` (default is the longer of five minutes and three controller polling intervals) |

`checksum_errors` counts complete frames rejected for an invalid checksum since
boot. Incomplete frames and stray bytes do not count. A rejected frame cannot
refresh either indicator.

The following counters also reset on ESP restart. They publish only
when changed, at the next diagnostic update.

| Counter | What increments it |
| --- | --- |
| `controller_timeouts` | One per silence interval crossing after the first valid controller status. Another reply must arrive before a new outage can count. |
| `iq_routine_polls` | A scheduled query after discovery while the last IQ reply is still fresh. |
| `iq_recovery_attempts` | Each IQ status query sent after a previously seen module goes silent. Initial discovery and its retries are excluded. |
| `iq_recoveries` | The first valid IQ reply after one or more recovery queries. Further replies do not count until another query is sent. |

`firmware_revision` reports the first 12 characters of the IQ2020 component's
Git commit at build time. Modified tracked component files add `-dirty`.
When Git metadata is unavailable, the value is `unknown`. A cached checkout
reports the commit used for that build, even if the branch has since advanced.
Use `versionstr` for the spa controller's own firmware version.

### FreshWater IQ timing

Use at least one IQ measurement (such as `iq_ph`) to enable queries.
For modules that reply only when asked, choose a routine interval shorter
than the stale timeout. In the example, four minutes without a valid reply
triggers a routine query. A reply restarts that timer. Five minutes of silence
marks the link stale and starts recovery. General spa polling keeps its own
schedule throughout.

- `iq_poll_interval` is optional. Omit it to retain discovery and stale
  recovery only. With that default, a module that needs periodic queries
  can record recoveries during normal operation. When set, the interval must
  be between `5s` and `24h` and allow at least `5s` before the stale
  timeout. Unanswered routine polls repeat at the same interval while
  the link is still fresh.
- `iq_stale_timeout` accepts `10s` through `24h`. It controls both
  `iq_connected` and the switch to recovery. Recovery retries use
  `polling_rate` (default 65 seconds). No second IQ query is sent while a
  reply is pending. Discovery and routine queries never count as recoveries.
- `iq_consecutive_failures` counts consecutive IQ requests still unanswered
  after five seconds, including discovery and recovery. Any valid IQ status
  clears the streak. It is a measurement, so a streak that clears between
  diagnostic updates may never appear in Home Assistant.
- `iq_last_response` is a UTC text sensor, for example
  `2026-01-02T03:04:05Z`. It updates on valid replies once ESPHome has
  synchronized its clock. A reply received before synchronization cannot
  supply a timestamp. Polling and stale detection use elapsed time even
  without a clock.

Unsolicited status also refreshes the link. The protocol cannot identify
which request caused a reply. The timestamp records when the ESP received
the module status. The water sample time remains unknown, and a valid
reply can repeat an earlier reading, including zero.
Silence leaves the last readings intact. See [FreshWater IQ polling](debugging.md#freshwater-iq-polling)
for recovery behavior.
