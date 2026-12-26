"""Run extracted production control logic with framework and transport stubs."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def method(source, signature):
    start = source.index(signature)
    opening = source.index("{", start)
    depth, end = 1, opening + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


def harness(component):
    source = (component / "iq2020.cpp").read_text(encoding="utf-8-sig")
    header = (component / "iq2020.h").read_text(encoding="utf-8-sig")
    selects = (component / "select" / "iq2020_select.cpp").read_text(encoding="utf-8-sig")
    lights_start = source.index("\t\t\t// Record the color cycle state")
    lights_end = source.index("#endif", lights_start)
    filters_start = source.index('ESP_LOGD(TAG, "Changed Current Temp:')
    filters_start = source.index("\n\t\t\t}", filters_start) + len("\n\t\t\t}")
    filters_end = source.index("\n\t\t\treconcileTemperature();", filters_start)
    defines = "\n".join(re.findall(r"^#define .+$", header, flags=re.M))
    code = r'''
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <vector>
#define USE_IQ2020_SELECT
#ifndef TEST_NO_NUMBER
#define USE_IQ2020_NUMBER
#endif
#define ESP_LOGD(...)
unsigned long millis() { return 1000; }
struct Traits {
    std::vector<std::string> options = {"Violet","Blue","Cyan","Green","White","Yellow","Red","Cycle","Cycle Off"};
    const std::vector<std::string>& get_options() { return options; }
};
class IQ2020Select {
public:
    int select_id = 1;
    Traits traits;
    std::string reported;
    void publish_state(const std::string& value) { reported = value; }
    void publish_state_ex(int);
};
struct Number { void publish_state(int) {} };
'''
    code += defines + r'''
IQ2020Select *g_iq2020_select[SELECTCOUNT] = {};
Number *g_iq2020_number[NUMBERCOUNT] = {};
class IQ2020Component {
public:
    int select_state[SELECTCOUNT], select_pending[SELECTCOUNT];
    int number_state[NUMBERCOUNT], number_pending[NUMBERCOUNT];
    int switch_state[SWITCHCOUNT] = {};
    int lights_cycle_on[4] = {}, lights_cycle_speed[4] = {}, lights_color_raw[4] = {1,1,1,1};
    int lights_cycle_request[4] = {}, lights_cycle_frozen[4] = {};
    unsigned char processingBuffer[256] = {};
    uint32_t audio_readback_at_ = 0;
    unsigned long next_poll = 0, next_retry = 0;
    int cmdlen = 140, ace_status = 0;
    bool active_ = true;
    uint8_t select_retry[SELECTCOUNT] = {}, number_retry[NUMBERCOUNT] = {};
    uint8_t light_best_distance[4] = {};
    unsigned long select_deadline[SELECTCOUNT] = {}, number_deadline[NUMBERCOUNT] = {};
    unsigned char audio_module_address = 0x33, salt_module_address = 0x29;
    std::vector<std::vector<unsigned char>> sent;
    size_t processed = 0;
    bool honors_cycle = false;
    IQ2020Component() {
        for (int i=0;i<SELECTCOUNT;i++) select_state[i]=select_pending[i]=NOT_SET;
        for (int i=0;i<NUMBERCOUNT;i++) number_state[i]=number_pending[i]=NOT_SET;
        for (int i=0;i<4;i++) processingBuffer[20+i]=1;
    }
    void sendIQ2020Command(unsigned char,unsigned char,unsigned char,unsigned char *data,int len) {
        sent.emplace_back(data,data+len);
    }
    void setSwitchState(unsigned int id, int value) { switch_state[id] = value; }
    void selectAction(unsigned int,int,bool=false);
    void setSelectState(unsigned int,int);
#ifdef USE_IQ2020_NUMBER
    void numberAction(unsigned int,int,bool=false);
    void setNumberState(unsigned int,int);
#endif
    void status();
    void filterStatus();
    void apply() {
        while (processed < sent.size()) {
            const auto& cmd = sent[processed++];
            if (cmd.size()!=4 || cmd[0]!=0x17 || cmd[1]!=2) continue;
            int zone = cmd[2], action = cmd[3];
            auto& speed = processingBuffer[16+zone];
            auto& color = processingBuffer[20+zone];
            if (action==7) speed=std::min<int>(3,speed+1);
            if (action==6) speed=std::max<int>(0,speed-1);
            if (action==8 && honors_cycle) { speed=2; color=8; }
            if (action==4 || action==5) {
                color = action==5 ? (color>=7 ? 1 : color+1) : (color<=1 ? 7 : color-1);
                speed=0;
            }
            processingBuffer[12+zone] = speed!=0;
        }
    }
    void settle() {
        apply();
        for (int i=0;i<12;i++) { status(); apply(); }
        status();
        if (sent.size()!=processed) throw std::runtime_error("Control did not converge within 12 status updates");
    }
};
'''
    for name in ("selectAction", "setSelectState"):
        code += method(source, "void IQ2020Component::" + name + "(") + "\n"
    code += "#ifdef USE_IQ2020_NUMBER\n"
    code += method(source, "bool validNumberValue(") + "\n"
    for name in ("numberAction", "setNumberState"):
        code += method(source, "void IQ2020Component::" + name + "(") + "\n"
    code += "#endif\n"
    code += method(selects, "void IQ2020Select::publish_state_ex(") + "\n"
    code += "void IQ2020Component::status() {\n" + source[lights_start:lights_end] + "\n}\n"
    code += "void IQ2020Component::filterStatus() {\n" + source[filters_start:filters_end] + "\n}\n"
    code += r'''
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
void cycleOff() {
    for (bool supported : {false,true}) {
        IQ2020Select color;
        g_iq2020_select[1]=&color;
        IQ2020Component c;
        c.honors_cycle=supported;
        c.status();
        c.selectAction(1,8);
        c.apply();
        c.selectAction(SELECT_LIGHTS_CYCLE_SPEED,0);
        size_t off = c.sent.size();
        c.settle();
        require(c.processingBuffer[16]==0,"Off must stop a pending Cycle");
        require(c.select_pending[1]==NOT_SET,"Off must cancel pending Cycle color");
        for (size_t i=off;i<c.sent.size();i++)
            require(c.sent[i][3]!=7 && c.sent[i][3]!=8,"Off must not send a cycle-start command");
        c.selectAction(1,8);
        c.settle();
        require(c.processingBuffer[16]==2,"Cycle after Off must restart at Normal");
        c.selectAction(SELECT_LIGHTS_CYCLE_SPEED,0);
        c.selectAction(1,8);
        c.settle();
        require(c.processingBuffer[16]==2,"Later Cycle must supersede pending speed Off");
        require(c.select_pending[1]==NOT_SET,"Confirmed Cycle must clear its pending selection even if already reported");
        g_iq2020_select[1]=nullptr;
    }
}
void speedOnly() {
    IQ2020Select speed;
    speed.select_id=SELECT_LIGHTS_CYCLE_SPEED;
    speed.traits.options={"Off","Slow","Normal","Fast"};
    g_iq2020_select[SELECT_LIGHTS_CYCLE_SPEED]=&speed;
    IQ2020Component c;
    for (int i=0;i<3;i++) {
        c.processingBuffer[12+i]=1;
        c.processingBuffer[16+i]=i+1;
        c.processingBuffer[20+i]=8;
    }
    c.status();
    c.selectAction(SELECT_LIGHTS_CYCLE_SPEED,1);
    c.settle();
    for (int i=0;i<3;i++) require(c.processingBuffer[16+i]==1,"Speed must reach every running zone");
    require(c.processingBuffer[16+3]==0,"Speed must not start an unconfigured stopped zone");
    c.selectAction(SELECT_LIGHTS_CYCLE_SPEED,0);
    c.settle();
    for (int i=0;i<4;i++) require(c.processingBuffer[16+i]==0,"Off must stop zones without color selects");
    require(speed.reported=="Off","Speed select must confirm Off");
}
void layouts() {
    IQ2020Select solid, cycle;
    solid.traits.options.resize(7);
    g_iq2020_select[1]=&solid;
    for (int options : {8,9}) {
        cycle.select_id=2;
        cycle.traits.options.resize(options);
        g_iq2020_select[2]=&cycle;
        IQ2020Component c;
        c.status();
        c.selectAction(SELECT_LIGHTS_CYCLE_SPEED,3);
        c.settle();
        require(c.processingBuffer[16]==0,"Seven-option select must stay solid");
        require(c.processingBuffer[17]==3,"Speed must start the first cycle-capable select");
    }
    g_iq2020_select[2]=nullptr;
    IQ2020Component c;
    c.status();
    c.selectAction(SELECT_LIGHTS_CYCLE_SPEED,2);
    c.settle();
    require(c.sent.empty(),"Solid-only configuration must not start a cycle");
}
void frozenPanel() {
    for (int options : {8,9}) {
        IQ2020Select color;
        color.traits.options.resize(options);
        g_iq2020_select[1]=&color;
        IQ2020Component c;
        c.processingBuffer[12]=1;
        c.processingBuffer[16]=2;
        c.status();
        c.processingBuffer[12]=c.processingBuffer[16]=0;
        c.status();
        c.status();
        require(c.lights_cycle_frozen[0]==1,"Unchanged stopped color must remain frozen");
        require(color.reported==(options==8 ? "Cycle" : "Cycle Off"),"Existing option layouts must be preserved");
        c.processingBuffer[20]=2;
        c.status();
        require(c.lights_cycle_frozen[0]==0 && color.reported=="Blue","Panel solid-color change must clear frozen state");
        c.processingBuffer[12]=1;
        c.processingBuffer[16]=2;
        c.status();
        c.processingBuffer[12]=c.processingBuffer[16]=0;
        c.status();
        c.selectAction(1,2);
        c.settle();
        require(c.processingBuffer[20]==2 && color.reported=="Blue","Reselecting the frozen base color must step away and back");
        c.processingBuffer[12]=1;
        c.processingBuffer[16]=2;
        c.status();
        c.selectAction(1,2);
        c.settle();
        require(c.processingBuffer[16]==0 && c.processingBuffer[20]==2 && color.reported=="Blue",
                "Selecting a solid color must stop a running cycle before restoring its base color");
    }
}
void colorSteps() {
    IQ2020Component c;
    c.status();
    c.selectAction(1,7);
    c.settle();
    require(c.select_state[1]==7 && c.select_pending[1]==NOT_SET,"All six color steps must complete");
    c.sent.clear();
    c.selectAction(1,8);
    for (int i=0;i<12;i++) c.status(); // Drop all commands.
    require(c.sent.size()==4 && c.select_pending[1]==NOT_SET,"A stalled cycle must stop retrying");
}
void filters() {
    IQ2020Component c;
    c.processingBuffer[123]=44;
    c.processingBuffer[124]=1;
    c.processingBuffer[125]=30;
    c.processingBuffer[127]=1;
    c.cmdlen=123;
    c.filterStatus();
    require(c.switch_state[SWITCH_ECON]==0,"Short status must not read economy extension");
    c.cmdlen=140;
    c.filterStatus();
    require(c.switch_state[SWITCH_ECON]==1,"Economy status must not require numeric sensors");
#ifdef USE_IQ2020_NUMBER
    require(c.number_state[NUMBER_FILTER1_LENGTH]==300 && c.number_state[NUMBER_FILTER2_LENGTH]==30,
            "Filter status must decode little-endian minutes without numeric sensors");
    c.numberAction(NUMBER_FILTER1_LENGTH,60);
    require(c.sent.back()==std::vector<unsigned char>({2,0x41,60,0,30,0,0x80}),
            "Updating F1 must preserve the known F2 length");
    IQ2020Component unknown;
    unknown.numberAction(NUMBER_FILTER1_LENGTH,60);
    require(unknown.sent.empty(),"Unknown companion length must not be overwritten");
#endif
}
int main(int argc,char** argv) {
    try {
        require(argc==2,"Expected test case");
        std::string name=argv[1];
        if (name=="color-steps") colorSteps();
        else if (name=="cycle-off") cycleOff();
        else if (name=="speed-only") speedOnly();
        else if (name=="layouts") layouts();
        else if (name=="frozen-panel") frozenPanel();
        else if (name=="filters") filters();
        else throw std::runtime_error("Unknown test case");
    } catch (const std::exception& error) {
        std::fprintf(stderr,"%s\n",error.what());
        return 1;
    }
}
'''
    return code


class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory(prefix="iq2020-controls-")
        cls.addClassCleanup(cls.work.cleanup)
        compiler = next((shutil.which(name) for name in ("clang++", "g++", "cl") if shutil.which(name)), None)
        if compiler is None:
            raise RuntimeError("Native control tests require Clang, GCC, or an initialized MSVC developer shell.")
        cls.executables = []
        cls.economy_executables = []
        for component in ("iq2020", "iq2020-dev"):
            path = Path(cls.work.name) / (component + ".cpp")
            path.write_text(harness(ROOT / "components" / component), encoding="utf-8")
            for numbers in (True, False):
                exe = path.with_name(component + ("-numbers" if numbers else "-economy") + ".exe")
                if Path(compiler).stem.lower() == "cl":
                    command = [compiler, "/nologo", "/EHsc", "/std:c++17", str(path), "/Fe:" + str(exe)]
                    if not numbers:
                        command.append("/DTEST_NO_NUMBER")
                else:
                    command = [compiler, "-std=c++17", "-fsanitize=address,undefined", "-fno-omit-frame-pointer", str(path), "-o", str(exe)]
                    if not numbers:
                        command.append("-DTEST_NO_NUMBER")
                result = subprocess.run(command, cwd=cls.work.name, capture_output=True, text=True)
                if result.returncode:
                    raise RuntimeError(result.stdout + result.stderr)
                (cls.executables if numbers else cls.economy_executables).append(exe)

    def run_case(self, name, economy=False):
        for executable in self.executables + (self.economy_executables if economy else []):
            with self.subTest(component=executable.name):
                result = subprocess.run([str(executable), name], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_off_cancels_cycle_and_later_cycle_restarts(self):
        self.run_case("cycle-off")

    def test_speed_controls_running_zones_without_color_selects(self):
        self.run_case("speed-only")

    def test_seven_eight_and_nine_option_compatibility(self):
        self.run_case("layouts")

    def test_color_steps_and_stalled_cycle(self):
        self.run_case("color-steps")

    def test_panel_colors_clear_frozen_state(self):
        self.run_case("frozen-panel")

    def test_filter_and_economy_status_without_sensors(self):
        self.run_case("filters", economy=True)


def polling_harness(component):
    source = (component / "iq2020.cpp").read_text(encoding="utf-8-sig")
    header = (component / "iq2020.h").read_text(encoding="utf-8-sig")
    code = r'''
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>
#define ESP_LOGD(...)
#define ESP_LOGW(...)
#define ESP_LOGE(...)
#define USE_TEXT_SENSOR
#define USE_BINARY_SENSOR
#define USE_IQ2020_SELECT
#include <ctime>
#define USE_TIME
struct TextSensor {
    std::string state;
    void publish_state(const char *s) { state = s; }
};
namespace esphome {
struct ESPTime {
    static inline time_t clock = 0;
    static ESPTime from_epoch_utc(time_t) { return {}; }
    bool is_valid() const { return clock != 0; }
    size_t strftime(char *out, size_t n, const char *format) {
        return std::strftime(out, n, format, std::gmtime(&clock));
    }
};
}
unsigned long clock_ms = 1000;
unsigned long millis() { return clock_ms; }
void require(bool ok, const char *message) { if (!ok) throw std::runtime_error(message); }
void *checked_memcpy(void *dst, const void *src, size_t size) {
    auto d = reinterpret_cast<uintptr_t>(dst), s = reinterpret_cast<uintptr_t>(src);
    require(size == 0 || (d < s ? s - d >= size : d - s >= size), "Overlapping memcpy");
    return std::memcpy(dst, src, size);
}
#define memcpy checked_memcpy
struct Sensor {
    int state = -1, publications = 0;
    void publish_state(int next) { state = next; publications++; }
};
struct GPIO {
    void digital_write(bool) {}
    bool high = false;
    bool digital_read() { return high; }
};
struct Stream {
    std::vector<std::vector<unsigned char>> sent;
    void write_array(const unsigned char *data, int len) { sent.emplace_back(data, data + len); }
    void flush() {}
    int iq_count() const {
        return std::count_if(sent.begin(), sent.end(), [](const auto &packet) { return packet[1] == 0x37; });
    }
};
'''
    code += "\n".join(re.findall(r"^#define .+$", header, flags=re.M)) + "\n"
    code += method(header, "struct IQ2020Response") + r''';
class IQ2020Component {
public:
    Stream *stream_;
    GPIO *flow_control_pin_ = nullptr, *trigger_poll_pin_ = nullptr;
    Sensor *version_sensor_ = nullptr, *connectionkit_sensor_ = nullptr;
    Sensor *controller_connected_sensor_ = nullptr, *iq_connected_sensor_ = nullptr;
    Sensor *controller_response_age_sensor_ = nullptr, *iq_response_age_sensor_ = nullptr, *checksum_errors_sensor_ = nullptr;
    Sensor *controller_timeouts_sensor_ = nullptr, *iq_recovery_attempts_sensor_ = nullptr, *iq_recoveries_sensor_ = nullptr;
    IQ2020Response controller_response_, iq_response_;
    uint32_t diagnostic_update_interval_ = 5000, last_health_check_ = 0;
    TextSensor *iq_last_response_sensor_ = nullptr;
    Sensor *iq_routine_polls_sensor_ = nullptr, *iq_consecutive_failures_sensor_ = nullptr;
    uint32_t iq_poll_interval_ = 0, iq_stale_timeout_ = 0;
    uint32_t iq_routine_polls_ = 0, iq_consecutive_failures_ = 0;
    bool iq_awaiting_reply_ = false;
    uint32_t iq_recovery_attempts_ = 0, iq_recoveries_ = 0;
    bool iq_recovery_pending_ = false;
    uint32_t last_diagnostics_ = 0, checksum_errors_ = 0, last_iq_poll = 0;
    int got_audio_data = 0;
    uint32_t audio_readback_at_ = 0;
    int select_pending[SELECTCOUNT], select_state[SELECTCOUNT] = {};
    uint8_t select_retry[SELECTCOUNT] = {};
    unsigned long select_deadline[SELECTCOUNT] = {};
    void setSelectState(int, int) {}
    void selectAction(int, int, bool) {}
    void updateCommunication(uint32_t);
    void onIQStatus();
    void onControllerStatus();
    bool iqConfigured() const;
    void pollIQ(uint32_t);
#ifdef USE_SENSOR
    Sensor *iq_va_sensor_ = nullptr, *iq_vb_sensor_ = nullptr, *iq_vc_sensor_ = nullptr;
    Sensor *iq_orp_sensor_ = nullptr, *iq_chlorine_sensor_ = nullptr, *iq_ph_sensor_ = nullptr;
    Sensor *iq_hoursleft_sensor_ = nullptr;
#endif
    bool active_ = true, legacy_polling_ = false, version_polling_done = false;
    int delay_start_ = 30, version_poll_count = 0, iq_attempts_ = 0, polling_rate_ = 65;
    unsigned long activate_at_ = 0, next_poll = 0, next_retry = 0;
    unsigned long connectionKit = 1, last_pin_check_time = 0;
    int switch_pending[SWITCHCOUNT], switch_state[SWITCHCOUNT] = {};
    uint8_t switch_retry[SWITCHCOUNT] = {};
    uint32_t switch_deadline[SWITCHCOUNT] = {};
    int pending_temp = NOT_SET, pending_temp_cmd = NOT_SET, pending_temp_retry = 0;
    unsigned long temp_command_deadline_ = 0;
    std::string versionstr;
    unsigned char outboundBuffer[IQ2020OUTBUFLEN] = {}, processingBuffer[IQ202BUFLEN] = {};
    int processingBufferLen = 0;
    std::vector<std::vector<unsigned char>> received;
    IQ2020Component(Stream *stream) : stream_(stream) {
        std::fill_n(switch_pending, SWITCHCOUNT, NOT_SET);
        std::fill_n(select_pending, SELECTCOUNT, NOT_SET);
    }
    void accept() {}
    void read() {}
    void flush() {}
    void write() {}
    void cleanup() {}
    void setSwitchState(int, bool) {}
    void set_active(bool value) { active_ = value; }
    void switchAction(int, int, bool) {}
    void loop();
    void pollState();
    void sendIQ2020Command(unsigned char, unsigned char, unsigned char, unsigned char*, int);
    void processRawIQ2020Data(unsigned char*, int);
    int processIQ2020Command() {
        if (processingBufferLen == 0 || processingBufferLen < processingBuffer[0]) return 0;
        int length = processingBuffer[0];
        received.emplace_back(processingBuffer, processingBuffer + length);
        return length;
    }
    void begin() {
'''
    start = source.index("\t// If configured active, hold off")
    end = source.index("\n}\n", start)
    code += source[start:end] + "\n}\n};\n"
    code += "#ifdef USE_SENSOR\n" + method(source, "bool IQ2020Component::iqConfigured(") + "\n"
    code += method(source, "void IQ2020Component::pollIQ(") + "\n#endif\n"
    for name in ("loop", "pollState", "sendIQ2020Command", "processRawIQ2020Data",
                 "onControllerStatus", "onIQStatus", "updateCommunication"):
        code += method(source, "void IQ2020Component::" + name + "(") + "\n"
    code += r'''
void startup() {
    Stream stream;
    Sensor sensor;
    IQ2020Component c(&stream);
#ifdef USE_SENSOR
    c.iq_ph_sensor_ = &sensor;
#endif
    clock_ms = 1000;
    c.begin();
    for (clock_ms = 1001; clock_ms < 31000; ++clock_ms) c.loop();
    require(stream.sent.empty(), "Startup delay must prevent transmission");
    require(c.iq_attempts_ == 0 && !c.version_polling_done, "Inactive polls must not consume attempts");
    clock_ms = 31006;
    c.loop();
    require(c.active_, "Startup delay must automatically enable transmission");
#ifdef USE_SENSOR
    require(stream.iq_count() == 1, "pH-only config must poll after activation");
#else
    require(stream.sent.size() == 1 && stream.sent[0][5] == 2, "No-sensor config must still poll spa");
#endif
    IQ2020Component version(&stream);
    version.version_sensor_ = &sensor;
    version.active_ = false;
    version.pollState();
    require(version.version_poll_count == 0, "Inactive version polls must not consume attempts");
}
void retry() {
#ifdef USE_SENSOR
    Stream stream;
    Sensor sensor;
    IQ2020Component c(&stream);
    c.iq_orp_sensor_ = &sensor;
    clock_ms = 1000; c.pollState();
    c.next_poll = 6000;
    clock_ms = 5000; c.onControllerStatus();
    clock_ms = 6000; c.loop();
    clock_ms = 10000; c.onControllerStatus();
    clock_ms = 11000; c.loop();
    require(stream.iq_count() == 3, "ORP-only config must make initial attempts");
    require(c.iq_consecutive_failures_ == 2 && c.iq_routine_polls_ == 0, "Missed discovery replies");
    clock_ms = 12000; c.pollState();
    require(stream.sent.back()[5] == 2, "General polling must continue between IQ retries");
    c.next_poll = 200000;
    clock_ms = 75999; c.loop();
    require(stream.iq_count() == 3, "Retry must respect the 65-second interval");
    clock_ms = 76000; c.loop();
    require(stream.iq_count() == 4, "IQ retry must not be postponed by other spa traffic");
    c.next_poll = 300000;
    clock_ms = 141000; c.loop();
    require(stream.iq_count() == 5, "Unanswered IQ polls must continue retrying");
    c.onIQStatus();
    require(c.iq_consecutive_failures_ == 0, "A valid reply clears discovery misses");
    clock_ms = 206000; c.next_poll = clock_ms; c.loop();
    require(stream.iq_count() == 5 && stream.sent.back()[5] == 2, "A received IQ response must stop retries");
    require(c.iq_recovery_attempts_ == 0 && c.iq_recoveries_ == 0, "Discovery is not recovery");
    c.iq_response_ = {};
    c.polling_rate_ = 5;
    c.last_iq_poll = UINT32_MAX - 1000;
    c.next_poll = UINT32_MAX;
    clock_ms = c.last_iq_poll + 4999; c.loop();
    require(stream.iq_count() == 5, "Wrapped retry must not fire early");
    clock_ms = c.last_iq_poll + 5000; c.loop();
    require(stream.iq_count() == 6, "Retry interval must support custom rates and clock wraparound");
#endif
}
void cadence() {
    Stream stream;
    IQ2020Component c(&stream);
    clock_ms = 1000;
    c.polling_rate_ = 73;
    c.next_poll = 6000;
#ifdef USE_IQ2020_AUDIO
    for (int i = 0; i < 3; ++i) {
        c.pollState();
        require(stream.sent.back()[5] == 0x19, "Expected audio discovery");
        c.onControllerStatus();
        if (i < 2) require(c.next_poll == 6000, "Discovery must finish before slowing down");
    }
#endif
    c.pollState();
    require(stream.sent.back()[5] == 2, "Lights alone or exhausted audio discovery must permit general polling");
    c.onControllerStatus();
    require(c.next_poll == 74000, "Status must restore custom interval");
    auto count = stream.sent.size();
    clock_ms = 73999; c.loop();
    require(stream.sent.size() == count, "No five-second polling after valid status");
    clock_ms = 74000; c.loop();
    require(stream.sent.size() == count + 1, "Next poll due at configured interval");
    clock_ms = UINT32_MAX - 2000; c.onControllerStatus();
    clock_ms = uint32_t(clock_ms + 5000); c.loop();
    require(stream.sent.size() == count + 1, "Wrapped deadline must not trigger early");
    clock_ms += 68000; c.loop();
    require(stream.sent.size() == count + 2, "Wrapped deadline must still fire");
}
void audioReadback() {
    Stream stream;
    IQ2020Component c(&stream);
    c.got_audio_data = 5;  // Discovery already succeeded.
    c.select_pending[SELECT_AUDIO_SOURCE] = 4;
    c.select_retry[SELECT_AUDIO_SOURCE] = SWITCH_RETRY_COUNT;
    c.select_deadline[SELECT_AUDIO_SOURCE] = 4900;
    c.audio_readback_at_ = 0;
    c.next_poll = 0;
    clock_ms = UINT32_MAX; c.loop();
    require(stream.sent.empty(), "No early readback before rollover");
    clock_ms = 0; c.loop();
    require(stream.sent.size() == 1 && stream.sent.back()[5] == 0x19 && stream.sent.back()[6] == 0x01,
            "Explicit status query wins over a due general poll after discovery");
    // Startup discovery must not issue a second audio query for a pending request.
    c.got_audio_data = 0;
    c.select_state[SELECT_AUDIO_SOURCE] = NOT_SET;
    clock_ms = 99; c.loop();
    require(stream.sent.size() == 1, "Leave time for audio status");
    clock_ms = 100; c.loop();
    require(stream.sent.size() == 2 && stream.sent.back()[5] == 2, "Resume the deferred general poll");
    require(c.got_audio_data == 0, "Pending readback must preserve discovery attempts");
    c.got_audio_data = 5;
    c.onControllerStatus();
    clock_ms = 1000; c.loop();
    require(stream.sent.size() == 3 && stream.sent.back()[5] == 0x19, "General status cannot postpone audio readback");
    c.active_ = false;
    clock_ms = 2000; c.loop();
    c.active_ = true;
    clock_ms = 3000; c.loop();
    require(stream.sent.size() == 3 && c.select_pending[SELECT_AUDIO_SOURCE] == NOT_SET, "Passive mode cancels readback");
#ifdef USE_SENSOR
    Sensor sensor;
    c.iq_ph_sensor_ = &sensor;
    c.onIQStatus();
    c.iq_poll_interval_ = 5000;
    c.select_pending[SELECT_AUDIO_SOURCE] = 2;
    c.select_retry[SELECT_AUDIO_SOURCE] = SWITCH_RETRY_COUNT;
    c.select_deadline[SELECT_AUDIO_SOURCE] = 12900;
    c.audio_readback_at_ = 8000;
    c.next_poll = 8000;
    clock_ms = 8000; c.loop();
    require(stream.sent.size() == 4 && stream.iq_count() == 1, "IQ and audio queries must not collide");
    clock_ms = 8999; c.loop();
    require(stream.sent.size() == 4 && c.select_retry[SELECT_AUDIO_SOURCE] == SWITCH_RETRY_COUNT,
            "Deferring for an IQ reply cannot consume audio query attempts");
    clock_ms = 9000; c.loop();
    require(stream.sent.size() == 5 && stream.sent.back()[5] == 0x19, "Resume audio readback after IQ");
    clock_ms = 9100; c.loop();
    require(stream.sent.size() == 6 && stream.sent.back()[5] == 2, "Resume general status after both queries");
#endif
}
void diagnostics() {
    Stream stream;
    IQ2020Component c(&stream);
    Sensor controller, iq, controller_age, iq_age, errors;
    c.active_ = false;
    c.controller_connected_sensor_ = &controller;
    c.iq_connected_sensor_ = &iq;
    c.controller_response_age_sensor_ = &controller_age;
    c.iq_response_age_sensor_ = &iq_age;
    c.checksum_errors_sensor_ = &errors;
    clock_ms = 5000; c.loop();
    require(controller.state == 0 && iq.state == 0, "No replies at boot");
    require(controller_age.state == -1 && iq_age.state == -1, "Ages start unknown");
    c.onControllerStatus();
    clock_ms = 7000; c.onIQStatus();
    c.checksum_errors_ = 2;
    clock_ms = 10000; c.loop();
    require(controller.state == 1 && iq.state == 1, "Both links active");
#ifdef USE_SENSOR
    require(controller_age.state == 5 && iq_age.state == 3 && errors.state == 2, "Independent ages and errors");
#endif
    clock_ms = 200000; c.loop();
    require(controller.state == 0 && iq.state == 1, "Three missed status intervals");
    clock_ms = 307000; c.onControllerStatus(); c.loop();
    require(controller.state == 1 && iq.state == 0, "Controller status cannot refresh IQ");
    c.active_ = true;
    clock_ms += 5000; c.loop();
    require(stream.iq_count() == 0, "Passive diagnostics must not initiate IQ discovery");
    IQ2020Response old;
    old.record(UINT32_MAX - 999);
    old.update(1000);
    require(old.age_ms == 2000, "Age crosses rollover");
    old.update(UINT32_MAX - 1000);
    old.update(5000);
    require(!old.recent(300000), "A stale link cannot return after a clock cycle");
}
void counters() {
#ifdef USE_SENSOR
    Stream stream;
    IQ2020Component c(&stream);
    Sensor timeouts, attempts, recoveries, age, health;
    c.controller_timeouts_sensor_ = &timeouts;
    c.iq_recovery_attempts_sensor_ = &attempts;
    c.iq_recoveries_sensor_ = &recoveries;
    c.controller_response_age_sensor_ = &age;
    c.controller_connected_sensor_ = &health;
    c.diagnostic_update_interval_ = 60000;
    clock_ms = 60000; c.loop();
    require(timeouts.state == 0 && attempts.state == 0 && recoveries.state == 0, "Counters start at zero");
    require(age.publications == 0 && stream.iq_count() == 0, "Counters alone cannot activate IQ discovery");
    c.onControllerStatus();
    clock_ms = 65000; c.loop();
    require(health.state == 1 && age.publications == 0, "Connectivity independent of numeric interval");
    clock_ms = 119999; c.loop();
    require(age.publications == 0, "Numeric interval cannot fire early");
    clock_ms = 120000; c.loop();
    require(age.state == 60 && timeouts.publications == 1, "Publish age and suppress unchanged counters");
    clock_ms = 255000; c.loop();
    require(health.state == 0 && timeouts.state == 1, "Timeout counted at threshold");
    clock_ms = 450000; c.loop();
    require(timeouts.state == 1 && timeouts.publications == 2, "Prolonged silence counts once");
    c.onControllerStatus();
    clock_ms += 195000; c.onControllerStatus(); c.loop();
    require(timeouts.state == 2, "Late reply before loop must not erase a timeout");
    c.iq_ph_sensor_ = &age;
    c.onIQStatus();
    clock_ms += 300000; c.loop();
    require(attempts.state == 1 && recoveries.state == 0, "Only count transmitted recovery probes");
    clock_ms += 65000; c.loop();
    require(attempts.state == 2 && recoveries.state == 0, "Each probe counts");
    c.onIQStatus(); c.onIQStatus();
    clock_ms += 60000; c.loop();
    require(recoveries.state == 1 && attempts.state == 2, "Multiple replies settle one recovery");
    c.active_ = false;
    clock_ms += 300000; c.loop(); c.onIQStatus();
    require(c.iq_recoveries_ == 1 && c.iq_recovery_attempts_ == 2, "Passive traffic cannot manufacture recoveries");

    c.last_diagnostics_ = UINT32_MAX - 1000;
    int before = age.publications;
    clock_ms = c.last_diagnostics_ + 59999; c.loop();
    require(age.publications == before, "Wrapped numeric interval fired early");
    clock_ms++; c.loop();
    require(age.publications == before + 1, "Wrapped numeric interval did not fire");
    IQ2020Response wrapped;
    wrapped.record(UINT32_MAX - 999);
    wrapped.update(4000, 5000);
    wrapped.update(8000, 5000);
    require(wrapped.timeouts == 1, "Timeout must survive rollover");
#endif
}
void routine() {
#ifdef USE_SENSOR
    Stream stream;
    Sensor sensor, polls, misses, connected;
    IQ2020Component c(&stream);
    c.iq_ph_sensor_ = &sensor;
    c.iq_routine_polls_sensor_ = &polls;
    c.iq_consecutive_failures_sensor_ = &misses;
    c.iq_connected_sensor_ = &connected;
    c.iq_poll_interval_ = 60000;
    c.iq_stale_timeout_ = 150000;
    c.diagnostic_update_interval_ = 1000;
    clock_ms = 10000; c.onIQStatus();
    clock_ms = 69999; c.loop();
    require(stream.iq_count() == 0 && polls.state == 0, "Do not poll early");
    c.onIQStatus();  // Unsolicited traffic starts a new interval.
    clock_ms = 129998; c.onControllerStatus(); c.loop();
    require(stream.iq_count() == 0, "Unsolicited IQ reply prevents unnecessary queries");
    clock_ms++; c.next_poll = clock_ms; c.loop();
    require(stream.iq_count() == 1 && stream.sent.back()[1] == 0x37, "Routine query wins arbitration");
    clock_ms += 1000; c.loop();
    require(stream.sent.back()[5] == 2 && polls.state == 1, "Controller poll resumes");
    c.onIQStatus();
    require(!c.iq_recoveries_ && !c.iq_recovery_attempts_, "Routine reply is not recovery");
    clock_ms += 60000; c.loop();
    require(polls.state == 2 && misses.state == 0, "Routine count");
    clock_ms += 4999; c.loop();
    require(!c.iq_consecutive_failures_, "Reply window still open");
    clock_ms++; c.loop();
    require(c.iq_consecutive_failures_ == 1, "Timeout at five seconds");
    clock_ms += 55000; c.loop();
    require(polls.state == 3 && misses.state == 1 && connected.state == 1, "One miss per unanswered poll");
    clock_ms += 5000; c.loop();
    require(misses.state == 2 && c.iq_recovery_attempts_ == 0, "Repeated misses before stale");
    clock_ms += 25000; c.loop();
    require(connected.state == 0 && c.iq_recovery_attempts_ == 1 && polls.state == 3,
            "Stale overrides routine and starts recovery");
    clock_ms += 64999; c.loop();
    require(c.iq_recovery_attempts_ == 1 && misses.state == 3, "Recovery retries respect controller cadence");
    clock_ms++; c.loop();
    require(c.iq_recovery_attempts_ == 2, "Recovery retry due");
    c.onIQStatus(); c.onIQStatus();
    clock_ms += 5000; c.loop();
    require(c.iq_recoveries_ == 1 && misses.state == 0 && connected.state == 1, "Reply clears miss streak once");
    c.active_ = false;
    clock_ms += 60000; c.loop();
    require(c.iq_routine_polls_ == 3, "Passive mode never schedules routine queries");
#endif
}
void routine_day() {
#ifdef USE_SENSOR
    // A module that only answers queries should never need recovery when
    // every four-minute poll succeeds, even across a millis() rollover.
    Stream stream;
    Sensor sensor;
    IQ2020Component c(&stream);
    c.iq_ph_sensor_ = &sensor;
    c.iq_poll_interval_ = 240000;
    c.iq_stale_timeout_ = 300000;
    c.diagnostic_update_interval_ = 30000;
    clock_ms = UINT32_MAX - 120000;
    c.onIQStatus();
    for (int second = 1; second <= 86400; ++second) {
        clock_ms = uint32_t(clock_ms + 1000);
        if (second % 65 == 0) c.onControllerStatus();
        c.loop();
        require(c.iq_awaiting_reply_ == (second % 240 == 0), "Routine poll cadence drifted");
        if (c.iq_awaiting_reply_) c.onIQStatus();
    }
    require(stream.iq_count() == 360 && c.iq_routine_polls_ == 360, "Expected 360 routine polls");
    require(!c.iq_recovery_attempts_ && !c.iq_recoveries_ && !c.iq_consecutive_failures_,
            "Normal request-response traffic must not record outages");
#endif
}
void iq_time() {
    Stream stream;
    IQ2020Component c(&stream);
    TextSensor stamp;
    c.iq_last_response_sensor_ = &stamp;
    c.iq_poll_interval_ = 5000;
    c.iq_stale_timeout_ = 10000;
    clock_ms = UINT32_MAX - 2000; c.onIQStatus();
    require(stamp.state.empty(), "Do not emit an epoch before time sync");
    esphome::ESPTime::clock = 1704067200;
    c.onControllerStatus();
    require(stamp.state.empty(), "Unrelated traffic must not timestamp IQ");
    c.onIQStatus();
    require(stamp.state == "2024-01-01T00:00:00Z", "ISO UTC IQ receipt time");
    clock_ms = 2999; c.loop();
    require(!stream.iq_count(), "Timestamp alone must stay passive");
#ifdef USE_SENSOR
    Sensor sensor;
    c.iq_orp_sensor_ = &sensor;
    clock_ms++; c.loop();
    require(c.iq_routine_polls_ == 1, "Routine query crosses millis rollover");
    clock_ms = 7999; c.loop();
    require(!c.iq_recovery_attempts_, "No overlapping recovery while reply pending");
    clock_ms++; c.loop();
    require(c.iq_recovery_attempts_ == 1 && c.iq_consecutive_failures_ == 1, "Late loop allows full window");
    esphome::ESPTime::clock += 10; c.onIQStatus();
    require(stamp.state == "2024-01-01T00:00:10Z", "Repeated statuses update receipt time");
#endif
}
void recovery() {
#ifdef USE_SENSOR
    Stream stream;
    Sensor sensor;
    IQ2020Component c(&stream);
    c.iq_ph_sensor_ = &sensor;
    c.diagnostic_update_interval_ = 3600000;
    clock_ms = 1000; c.pollState(); c.onIQStatus();
    require(stream.iq_count() == 1 && stream.sent.back()[5] == 2, "Initial discovery resumes general polling");
    clock_ms = 300999; c.onControllerStatus(); c.loop();
    require(stream.iq_count() == 1, "Do not probe a recently heard IQ");
    GPIO trigger;
    trigger.high = true;
    c.trigger_poll_pin_ = &trigger;
    clock_ms = 301000; c.loop();
    trigger.high = false;
    require(stream.sent.size() == 3, "Pin and IQ requests must not transmit together");
    require(stream.iq_count() == 2 && stream.sent.back()[5] == 0x23 && stream.sent.back()[6] == 0xd1,
            "IQ silence must restart status queries despite controller traffic");
    clock_ms = 302000; c.loop();
    require(stream.sent.size() == 4 && stream.sent.back()[5] == 2, "Pin request must resume after IQ");
    clock_ms = 365999; c.loop();
    require(stream.iq_count() == 2, "No recovery burst");
    clock_ms = 366000; c.loop();
    require(stream.iq_count() == 3, "Continue while silent");
    c.onIQStatus();
    clock_ms += 65000; c.loop();
    require(stream.iq_count() == 3, "A new valid response cancels recovery");
    c.active_ = false;
    clock_ms += 300000; c.loop();
    require(stream.iq_count() == 3, "No inactive recovery");
    c.active_ = true; c.polling_rate_ = 5;
    for (int i = 0; i < 3; ++i) {
        c.next_poll = clock_ms;
        c.loop();
        require(stream.iq_count() == 4 + i && stream.sent.back()[1] == 0x37, "Single retry on collision");
        clock_ms += 1000; c.loop();
        require(stream.sent.back()[5] == 2, "Missing IQ cannot starve controller polls");
        clock_ms += 4000;
    }
    c.polling_rate_ = 120; c.onIQStatus();
    clock_ms += 359999; c.loop();
    require(stream.iq_count() == 6, "Slow configurations allow at least three intervals");
    clock_ms++; c.loop();
    require(stream.iq_count() == 7, "Recovery must repeat after subsequent silence");
#endif
}
void receive() {
    Stream stream;
    IQ2020Component c(&stream);
    unsigned char batch[] = {2, 11, 6, 21, 22, 23, 24, 25, 4, 31};
    c.processRawIQ2020Data(batch, sizeof(batch));
    require(c.received == std::vector<std::vector<unsigned char>>{{2, 11}, {6, 21, 22, 23, 24, 25}},
            "Batched packets must survive overlapping compaction");
    require(c.processingBufferLen == 2, "Incomplete packet must remain buffered");
    unsigned char tail[] = {32, 33};
    c.processRawIQ2020Data(tail, sizeof(tail));
    require(c.received.back() == std::vector<unsigned char>{4, 31, 32, 33} && c.processingBufferLen == 0,
            "Fragmented packet must finish without corruption");
}
int main(int argc, char **argv) {
    try {
        require(argc == 2, "Expected test case");
        std::string name = argv[1];
        if (name == "startup") startup();
        else if (name == "retry") retry();
        else if (name == "cadence") cadence();
        else if (name == "audio-readback") audioReadback();
        else if (name == "diagnostics") diagnostics();
        else if (name == "counters") counters();
        else if (name == "routine") routine();
        else if (name == "routine-day") routine_day();
        else if (name == "iq_time") iq_time();
        else if (name == "recovery") recovery();
        else if (name == "receive") receive();
        else throw std::runtime_error("Unknown test case");
    } catch (const std::exception &error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 1;
    }
}
'''
    return code


class PollingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory(prefix="iq2020-polling-")
        cls.addClassCleanup(cls.work.cleanup)
        compiler = next((shutil.which(name) for name in ("clang++", "g++", "cl") if shutil.which(name)), None)
        if compiler is None:
            raise RuntimeError("Native polling tests require Clang, GCC, or an initialized MSVC developer shell.")
        cls.executables = []
        for component in ("iq2020", "iq2020-dev"):
            path = Path(cls.work.name) / (component + ".cpp")
            path.write_text(polling_harness(ROOT / "components" / component), encoding="utf-8")
            for variant in ("sensors", "no-sensors", "audio"):
                exe = path.with_name(component + "-" + variant + ".exe")
                if Path(compiler).stem.lower() == "cl":
                    command = [compiler, "/nologo", "/EHsc", "/std:c++17", str(path), "/Fe:" + str(exe)]
                else:
                    command = [compiler, "-std=c++17", "-fsanitize=address,undefined", "-fno-omit-frame-pointer", str(path), "-o", str(exe)]
                define = "/D" if Path(compiler).stem.lower() == "cl" else "-D"
                if variant == "sensors":
                    command.append(define + "USE_SENSOR")
                if variant == "audio":
                    command.append(define + "USE_IQ2020_AUDIO")
                result = subprocess.run(command, cwd=cls.work.name, capture_output=True, text=True)
                if result.returncode:
                    raise RuntimeError(result.stdout + result.stderr)
                cls.executables.append(exe)

    def run_case(self, name):
        for executable in self.executables:
            if executable.stem.endswith("-audio") and name not in ("cadence", "audio-readback"):
                continue
            with self.subTest(configuration=executable.name):
                result = subprocess.run([str(executable), name], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_startup_preserves_attempts_and_polls_without_chlorine(self):
        self.run_case("startup")

    def test_unanswered_iq_retries_without_starving_general_polling(self):
        self.run_case("retry")

    def test_configured_poll_rate_after_audio_or_lights_only(self):
        self.run_case("cadence")

    def test_audio_readback_arbitration_and_rollover(self):
        self.run_case("audio-readback")

    def test_independent_response_ages_health_and_rollover(self):
        self.run_case("diagnostics")

    def test_recovery_counters_and_independent_diagnostic_interval(self):
        self.run_case("counters")

    def test_routine_and_recovery_polling_with_consecutive_misses(self):
        self.run_case("routine")

    def test_day_of_successful_routine_polls_without_false_recoveries(self):
        self.run_case("routine-day")

    def test_iq_timestamp_and_rollover(self):
        self.run_case("iq_time")

    def test_recover_after_iq_silence_without_starving_general_polls(self):
        self.run_case("recovery")

    def test_batched_and_fragmented_receive_compaction(self):
        self.run_case("receive")


if __name__ == "__main__":
    unittest.main()
