import unittest
from collections import Counter
from unittest.mock import patch
from game import action, advance, begin, deck, draw, finish, game, player, points

class GameTest(unittest.TestCase):
    def board(self):
        return game() | dict(players=[player(n) | dict(status='active') for n in ('A','B','C')],
                             turn=0, phase='play', round=1)

    def test_deck_and_scoring(self):
        d = Counter(deck())
        self.assertEqual(d.total(),94)
        self.assertEqual([d[n] for n in range(13)],[1,1,*range(2,13)])
        self.assertEqual([d[x] for x in ('chance','freeze','three','×2')],[3,3,3,1])
        p = player('A') | dict(numbers=[1,2],modifiers=['+6','×2'])
        self.assertEqual(points(p),12)
        p['status']='bust'
        self.assertEqual(points(p),0)

    def test_opening_pause_and_turn_rotation(self):
        g=self.board()
        g['round']=0
        with patch('game.deck',return_value=[6,5,'freeze']):
            begin(g)
        self.assertEqual(g['dealer'],0)
        self.assertEqual(g['pending']['actor'],1)
        self.assertFalse(any(p['numbers'] for p in g['players']))
        self.assertFalse(action(g,0,'target',0))
        self.assertTrue(action(g,1,'target',2))
        self.assertEqual(g['players'][2]['status'],'frozen')
        self.assertEqual(g['players'][0]['numbers'],[5])
        self.assertEqual(g['turn'],1)
        self.assertFalse(action(g,1,'bank'))
        self.assertTrue(action(g,1,'draw'))
        self.assertEqual(g['turn'],0)

    def test_chance_duplicate_and_seven(self):
        g=self.board()
        p=g['players'][0]
        p.update(numbers=[0,1,2,3,4,5],modifiers=['×2','+4'],chance=True)
        g['deck']=[6,5]
        self.assertTrue(action(g,0,'draw'))
        self.assertFalse(p['chance'])
        self.assertEqual(g['turn'],1)
        draw(g,0)
        self.assertEqual(g['seven'],0)
        self.assertEqual(p['earned'],61)
        self.assertEqual(g['phase'],'result')

    def test_forced_draw_defer_and_stop(self):
        g=self.board()
        g['deck']=[9,4,4,'freeze','three']
        self.assertTrue(action(g,0,'draw'))
        self.assertTrue(action(g,0,'target',1))
        self.assertEqual(g['players'][1]['status'],'bust')
        self.assertEqual(g['deck'],[9])
        self.assertFalse(g['pending'])
        g=self.board()
        g['deck']=[9,4,'freeze',2,'three']
        action(g,0,'draw')
        action(g,0,'target',1)
        self.assertEqual(g['players'][1]['numbers'],[2,4])
        self.assertEqual(g['pending']['actor'],1)
        self.assertEqual(g['pending']['card'],'freeze')
        action(g,1,'target',2)
        self.assertEqual(g['players'][2]['status'],'frozen')

    def test_gift_chance_and_sole_player_freeze(self):
        g=self.board()
        g['players'][0]['chance']=True
        g['players'][1]['chance']=True
        g['deck']=['chance']
        action(g,0,'draw')
        self.assertEqual(g['pending']['targets'],[2])
        action(g,0,'target',2)
        self.assertTrue(g['players'][2]['chance'])
        self.assertEqual(g['turn'],1)
        g=self.board()
        for p in g['players'][1:]:
            p['status']='banked'
        g['players'][0]['numbers']=[8]
        g['deck']=['freeze']
        action(g,0,'draw')
        self.assertEqual(g['phase'],'result')
        self.assertEqual(g['players'][0]['earned'],8)

    def test_lobby_starts_with_three_or_eighteen(self):
        for size in (2, 3, 5, 18, 19):
            g=game()
            g['players']=[player('Test '+str(i)) for i in range(size)]
            with patch('game.deck',return_value=[4]*94):
                self.assertEqual(action(g,0,'start'),3<=size<=18)
            if 3<=size<=18:
                self.assertEqual(g['phase'],'play')
                self.assertTrue(all(p['numbers']==[4] for p in g['players']))
                self.assertEqual(g['turn'],1)

    def test_tied_200_then_winner_and_replay(self):
        g=self.board()
        for p in g['players'][:2]:
            p.update(score=201,status='banked')
        finish(g)
        self.assertEqual(g['phase'],'result')
        g['players'][1]['numbers']=[2]
        finish(g)
        self.assertEqual(g['winner'],1)
        self.assertTrue(action(g,2,'new'))
        self.assertEqual([p['score'] for p in g['players']],[0,0,0])

if __name__ == '__main__':
    unittest.main()
