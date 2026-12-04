"""Value modes: realistic values (default) never fit to the overall and have no development; EA FC / FM only follow the fit switch; a tab choice per player wins over the setting;
old settings with the fit on keep EA FC values."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv'))
import server  # noqa: E402

server.DATA = tempfile.mkdtemp()
server.CFG['pesdb'] = server.DATA
server.SET.update(values='real', ovr_fit=True)
assert server.vmode() == 'real' and not server.fit_on('real') and server.fit_on('ea') and server.fit_on('fm')
assert server.mmonths('real') == 0 and server.mmonths('ea') == server.months()
server.SET['ovr_fit'] = False
assert not server.fit_on('ea')
server.src_set(7, 'fm')
assert server.vmode(7) == 'fm' and server.vmode(8) == 'real'
server.src_set(7, 'real')   # the same as the setting: not kept
assert '7' not in server.SRC and server.vmode(7) == 'real'
server.SET_FILE = os.path.join(server.DATA, 'settings.json')
json.dump(dict(ovr_fit=True), open(server.SET_FILE, 'w'))
server.SET.pop('values')
server.settings_load()
assert server.vmode() == 'ea'
print('ok')
