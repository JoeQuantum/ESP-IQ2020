"""Extract current C++ methods; never maintain a second copy of driver logic."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPONENT = ROOT / 'components' / 'iq2020'


def block(text, marker):
    start = text.index(marker)
    opening = text.index('{', start)
    depth = 0
    tokens = re.finditer(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]', text[opening:])
    for token in tokens:
        if token.group() == '{':
            depth += 1
        elif token.group() == '}':
            depth -= 1
            if depth == 0:
                return text[start:opening + token.end()]
    raise ValueError(f'Unbalanced source block: {marker}')


def body(text, marker):
    selected = block(text, marker)
    return selected[selected.index('{') + 1:-1]


def generate(kind, component=COMPONENT):
    source = (component / 'iq2020.cpp').read_text()
    template = (Path(__file__).parent / f'{kind}.cpp.in').read_text()
    constants = '\n'.join(line for line in (component / 'iq2020.h').read_text().splitlines() if line.startswith('#define '))
    if kind in ('rx', 'poll'):
        header = (COMPONENT if component.name == 'iq2020-legacy' else component) / 'iq2020.h'
        constants += '\n#include <algorithm>\n#include <cstdint>\n' + block(header.read_text(), 'struct IQ2020Response') + ';'
    if kind == 'controls':
        methods = [block(source, 'bool validNumberValue('),
                   block((component / 'iq2020.h').read_text(), 'inline float iq2020MinimumTemperature(')]
        climate = (component / 'climate/iq2020_climate.cpp').read_text()
        limits = climate[climate.index('const float minimum ='):climate.index('return traits;')]
        methods.append('Limits visualLimits(bool celsius, bool coolzone_) { Limits traits;\n'
                       + limits + 'return traits; }')
        methods += [block(source, f'void IQ2020Component::{name}(') for name in
                   ['set_active', 'buttonAction', 'numberAction', 'setNumberState', 'loop', 'sendIQ2020Command', 'switchAction', 'setSwitchState',
                    'selectAction', 'setSelectState', 'setTempAction', 'sendPendingTemperature', 'reconcileTemperature']]
        methods += [block((COMPONENT / 'number/iq2020_number.cpp').read_text(), 'void IQ2020Number::control('),
                    block((COMPONENT / 'fan/iq2020_fan.cpp').read_text(), 'void IQ2020Fan::control(')]
        start = source.index('// IQ2020 -> Salt System Request')
        end = source.index('// IQ2020 -> SPA connection kit Response', start)
        # Keep the controller address/operation guard and the two salt branches.
        # The other connection-kit replies depend on unrelated platform stubs.
        controller = block(source, '// IQ2020 -> SPA connection kit Response')
        guard = controller[:controller.index('{') + 1]
        salt_ack = block(controller, 'if ((cmdlen == 9) && (processingBuffer[5] == 0xE1)')
        salt_status = block(controller, 'if ((cmdlen == 26) && (processingBuffer[5] == 0x1E)')
        methods.append('void IQ2020Component::saltFrame(unsigned char *processingBuffer, int cmdlen) {\n'
                       + source[start:end] + guard + '\n' + salt_ack + '\n' + salt_status + '\n}\n}')
        audio_ack = block(source, 'if ((cmdlen == 9) && (processingBuffer[5] == 0x19)')
        audio_status = block(source, 'if ((cmdlen == 19) && (processingBuffer[5] == 0x19)')
        methods.append('void IQ2020Component::audioFrame(unsigned char *processingBuffer, int cmdlen) {\n'
                       + audio_ack + '\n' + audio_status + '\n}')
        ack = block(source, 'if ((pending_temp != NOT_SET) && (cmdlen == 9)')
        methods.append('void IQ2020Component::acknowledgeTemperature() { int cmdlen=9; unsigned char processingBuffer[9]={0,0,0,0,0,1,9,6,0};\n' + ack + '\n}')
        lights = block(source, 'if ((cmdlen == 28) && (processingBuffer[5] == 0x17) && (processingBuffer[6] == 0x05))')
        intensity = block(lights[lights.index('#ifdef USE_IQ2020_NUMBER'):], 'for (int i = 0; i < 4; i++)')
        methods.append('void IQ2020Component::lightReport(unsigned char value) {\n'
                       'unsigned char processingBuffer[28]{}; processingBuffer[8] = value;\n' + intensity + '\n}')
    elif kind == 'rx':
        methods = [block(source, signature) for signature in ['int readCounterEx(', 'void IQ2020Component::processRawIQ2020Data(', 'int IQ2020Component::nextPossiblePacket(']]
        prefix = source[source.index('int IQ2020Component::processIQ2020Command() {'):source.index('\n\t// Spa Connection Kit -> IQ2020 Request')]
        iq = block(source, 'if ((processingBuffer[2] == 0x37)')
        if component.name != 'iq2020-legacy':
            methods += [block(source, 'void IQ2020Component::' + name + '(')
                        for name in ('onIQStatus', 'onControllerStatus')]
            methods.append(block(source, 'bool IQ2020Component::iqConfigured('))
            controller = block(source, '// IQ2020 -> SPA connection kit Response')
            start = controller.index('if (((cmdlen == 140)')
            guard = controller[:controller.index('{') + 1]
            status = controller[start:controller.index('onControllerStatus();', start)]
            iq += '\n' + guard + '\n' + status + 'onControllerStatus();\n}\n}'
        methods.append(prefix + '\n' + iq + '\nreturn cmdlen;\n}')
    elif kind == 'audio':
        methods = ['void titleReply(){int responded=0;\n' + body(source, 'else if (processingBuffer[6] == 0x06) { // Song title') + '\n}',
                   'void artistReply(){int responded=0;\n' + body(source, 'else if (processingBuffer[6] == 0x07) { // Artist name') + '\n}']
    elif kind == 'temperature':
        methods = [block(source, 'float parseTemperature(')]
        start = source.index('// Detect units from an intact field')
        end = source.index('#ifdef USE_SENSOR\n\t\t\t// Temperature sensors', start)
        methods += ['void IQ2020Component::temperatures(){float heaterActive=0;\n' + source[start:end] + '\n}']
    elif kind == 'select':
        select = (component / 'select/iq2020_select.cpp').read_text()
        methods = [block(select, f'void IQ2020Select::{name}(')
                   for name in ('setup', 'control', 'publish_state_ex')]
    elif kind == 'outbound':
        methods = [block(source, 'void IQ2020Component::sendIQ2020Command(')]
    elif kind == 'poll':
        methods = [block(source, name) for name in ('bool IQ2020Component::iqConfigured(',
                   'void IQ2020Component::pollIQ(', 'void IQ2020Component::pollState(')]
    else:
        raise ValueError(kind)
    return constants + '\n' + template.replace('// PRODUCTION_METHODS', '\n'.join(methods))
