"""A legend of the database (no club) is not the active player of the same name; a player is not the one of the same name at a club where his namesake plays."""
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv'))
import server  # noqa: E402

server.M = types.SimpleNamespace(name={1: 'Ronaldo', 2: 'Rodri', 3: 'Rodri', 4: 'Marcelo'}, club_of={2: 10, 3: 11}, team={10: 'FC Barcelona', 11: 'KA Akureyri'})
ok = server.source_ok
assert not ok(1, 'Internacional', '')            # legend without a club: not the active Ronaldo
assert ok(4, '', '') and ok(4, 'Free agent', '')  # both without a club: may be the same
assert ok(2, 'FC Barcelona', 'FC Barcelona')     # the same club
assert not ok(3, 'FC Barcelona', 'KA Akureyri')  # Barcelona's Rodri is player 2, not the one at KA
assert ok(3, 'KA', 'KA Akureyri')
print('ok')
