import unittest
from kos_model.stone import Stone, strike


class StoneTests(unittest.TestCase):
    def test_partial_hit(self):
        original = Stone(10, 5)
        state, reward = strike(original, 3)
        self.assertEqual((state.health, reward, original.health), (7, 0, 10))

    def test_destroy_once(self):
        state, reward = strike(Stone(10, 5), 12)
        self.assertEqual((state.health, reward), (0, 5))
        self.assertEqual(strike(state, 1), (state, 0))

    def test_invalid_damage(self):
        for damage in (0, -1, True, 1.5):
            with self.subTest(damage=damage), self.assertRaises(ValueError):
                strike(Stone(10, 5), damage)

    def test_invalid_state(self):
        for health, reward in ((-1, 0), (1, -1)):
            with self.assertRaises(ValueError):
                Stone(health, reward)


if __name__ == "__main__":
    unittest.main()
