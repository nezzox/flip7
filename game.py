"""Server-authoritative rules for a multiplayer push-your-luck game."""
from random import SystemRandom

MIN_PLAYERS, MAX_PLAYERS = 3, 18

SHUFFLE = SystemRandom().shuffle
ACTIONS = {'freeze': 'Frys', 'three': 'Dra tre', 'chance': 'Andra chansen'}

def deck():
    cards = [n for n in range(13) for _ in range(max(1, n))]
    cards += ['+2', '+4', '+6', '+8', '+10', '×2'] + list(ACTIONS)*3
    SHUFFLE(cards)
    return cards

def game():
    return dict(phase='lobby', players=[], round=0, dealer=-1, turn=None,
                pending=None, queue=[], opening=[], deck=[], discard=[],
                log=[], leader=None, seven=None, rev=0, winner=None)

def player(name):
    return dict(name=name, score=0, numbers=[], modifiers=[], chance=False,
                status='ready', earned=0, cards=[], duplicate=None)

def note(g, msg):
    g['log'] = (g['log'] + [msg])[-9:]

def points(p):
    if p['status'] == 'bust':
        return 0
    return sum(p['numbers']) * (2 if '×2' in p['modifiers'] else 1) + sum(
        int(c) for c in p['modifiers'] if c.startswith('+'))

def active(g):
    return [i for i, p in enumerate(g['players']) if p['status'] == 'active']

def finish(g, seven=None):
    g.update(phase='result', pending=None, queue=[], opening=[], seven=seven)
    for i, p in enumerate(g['players']):
        p['earned'] = points(p) + (15 if seven == i else 0)
        p['score'] += p['earned']
    best = max(p['score'] for p in g['players'])
    leaders = [i for i, p in enumerate(g['players']) if p['score'] == best]
    if best >= 200 and len(leaders) == 1:
        g.update(phase='won', winner=leaders[0])
    elif best >= 200:
        note(g, 'Lika i toppen! Ni spelar vidare.')

def draw(g, i, defer=None):
    if not g['deck']:
        g['deck'], g['discard'] = g['discard'], []
        SHUFFLE(g['deck'])
    if not g['deck']:
        finish(g)
        return
    c = g['deck'].pop()
    p = g['players'][i]
    p['cards'].append(c)
    if type(c) is int:
        if c in p['numbers']:
            if p['chance']:
                p['chance'] = False
                note(g, f'{p["name"]} räddade sin runda med Andra chansen.')
            else:
                p.update(status='bust', duplicate=c)
                note(g, f'{p["name"]} drog en till {c} och sprack.')
        else:
            p['numbers'].append(c)
            note(g, f'{p["name"]} drog {c}.')
            if len(p['numbers']) == 7:
                note(g, f'{p["name"]} fick sju olika! +15 poäng.')
                finish(g, i)
    elif c == 'chance' and not p['chance']:
        p['chance'] = True
        note(g, f'{p["name"]} fick Andra chansen.')
    elif c in ACTIONS:
        note(g, f'{p["name"]} drog {ACTIONS[c]}.')
        action = dict(actor=i, card=c)
        if defer is not None and c != 'chance':
            defer.append(action)
        else:
            g['queue'].insert(0, action)
    else:
        p['modifiers'].append(c)
        note(g, f'{p["name"]} drog {c}.')

def advance(g):
    """Continue until the next player decision or the round ends."""
    k = len(g['players'])
    while g['phase'] == 'play' and not g['pending']:
        if not active(g):
            finish(g)
            return
        if g['queue']:
            a = g['queue'].pop(0)
            a['targets'] = active(g) if a['card'] != 'chance' else [
                i for i in active(g) if i != a['actor'] and not g['players'][i]['chance']]
            if a['targets']:
                if a['targets'] == [a['actor']] and a['card'] != 'chance':
                    resolve(g, a, a['actor'])
                else:
                    g['pending'] = a
            continue
        if g['opening']:
            i = g['opening'].pop(0)
            if i in active(g):
                draw(g, i)
            continue
        for offset in range(1, k+1):
            i = (g['turn'] + offset) % k
            if i in active(g):
                g['turn'] = i
                return

def resolve(g, a, target):
    p = g['players'][target]
    if a['card'] == 'freeze':
        p['status'] = 'frozen'
        note(g, f'{p["name"]} frystes och behåller sina poäng.')
    elif a['card'] == 'chance':
        p['chance'] = True
        note(g, f'{p["name"]} fick Andra chansen.')
    else:
        note(g, f'{p["name"]} måste dra tre.')
        later = []
        for _ in range(3):
            if g['phase'] != 'play' or p['status'] != 'active':
                break
            draw(g, target, later)
        if g['phase'] == 'play' and p['status'] == 'active':
            g['queue'].extend(later)
        elif g['phase'] == 'play':
            g['queue'] = [q for q in g['queue'] if q['actor'] != target or q['card'] != 'chance']

def can_bank(p):
    return bool(p['numbers'] or p['modifiers'] or p['chance'])

def begin(g):
    k = len(g['players'])
    g['dealer'] = (g['dealer']+1) % k
    first = (g['dealer']+1) % k
    for p in g['players']:
        g['discard'].extend(p['cards'])
        p.update(numbers=[], modifiers=[], chance=False, status='active',
                 earned=0, cards=[], duplicate=None)
    g.update(phase='play', turn=(first-1)%k, pending=None, queue=[],
             opening=[(first+i)%k for i in range(k)], seven=None,
             round=g['round']+1, log=[])
    if g['round'] == 1:
        g['deck'] = deck()
    note(g, f'Runda {g["round"]}.')
    advance(g)

def action(g, i, move, target=None):
    p = g['players'][i]
    if move == 'new' and g['phase'] == 'won':
        g.update(phase='lobby', round=0, dealer=-1, deck=[], discard=[], winner=None, seven=None, log=[])
        for p in g['players']:
            p.update(player(p['name']))
        begin(g)
    elif move == 'start' and g['phase'] == 'lobby' and MIN_PLAYERS <= len(g['players']) <= MAX_PLAYERS:
        begin(g)
    elif move == 'next' and g['phase'] == 'result':
        begin(g)
    elif g['phase'] == 'play':
        a = g['pending']
        if a:
            if move != 'target' or a['actor'] != i or type(target) is not int or target not in a['targets']:
                return False
            g['pending'] = None
            resolve(g, a, target)
            advance(g)
        elif g['turn'] == i and move == 'draw':
            draw(g, i)
            advance(g)
        elif g['turn'] == i and move == 'bank' and can_bank(p):
            p['status'] = 'banked'
            note(g, f'{p["name"]} stannade på {points(p)} poäng.')
            advance(g)
        else:
            return False
    else:
        return False
    return True
