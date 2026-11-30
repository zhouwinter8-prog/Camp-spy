import unittest
from barge_in_policy import BargeInPolicy

class PolicyTest(unittest.TestCase):
    def test_normal_listening_is_immediate(self):
        self.assertTrue(BargeInPolicy().accept(.01,10))
    def test_playback_echo_and_short_noise_do_not_interrupt(self):
        p=BargeInPolicy();p.playback(True,10);p.observe(.025,10.1);p.begin()
        for i in range(80):
            now=10.4+i*.032;p.observe(.025,now);self.assertFalse(p.accept(.025,now))
        for i in range(4):
            now=13+i*.032;p.observe(.1,now);self.assertFalse(p.accept(.1,now))
        for i in range(10):
            now=13.2+i*.032;p.observe(.001,now);self.assertFalse(p.accept(.001,now))
    def test_sustained_voice_and_headphone_mode(self):
        counts=[]
        for mode in ('speaker','headphones'):
            p=BargeInPolicy(mode);p.playback(True,10);p.begin();i=0
            while not p.accept(.1,11.1+i*.032):i+=1;self.assertLess(i,20)
            counts.append(i)
        self.assertGreater(counts[0],counts[1])

    def test_nearby_user_can_interrupt_during_speaker_warmup(self):
        p=BargeInPolicy('speaker');p.playback(True,10);p.begin()
        # Speech begins 100ms into playback, while speaker echo calibration is active.
        interrupted=False
        for i in range(12):
            now=10.1+i*.032;p.observe(.035,now)
            if p.accept(.09,now):
                interrupted=True;break
        self.assertTrue(interrupted,'clear speech should not be discarded during warmup')

    def test_quiet_short_interjection_is_not_filtered_by_old_speaker_threshold(self):
        p=BargeInPolicy('speaker');p.playback(True,10);p.begin()
        interrupted=False
        for i in range(12):
            now=10.3+i*.032
            if p.accept(.025,now):
                interrupted=True;break
        self.assertTrue(interrupted,'nearby speech below the former 0.02 absolute threshold should interrupt')
    def test_delayed_loud_playback_does_not_interrupt_but_nearby_user_can(self):
        p=BargeInPolicy();p.playback(True,10);p.begin()
        # Generated speech may start after a silent prefix; calibrate after that prefix.
        for i in range(14):
            now=10.55+i*.032;p.observe(.035,now);self.assertFalse(p.accept(.035,now))
        for i in range(30):
            now=11+i*.032;p.observe(.035,now);self.assertFalse(p.accept(.035,now))
        self.assertTrue(any(p.accept(.15,12+i*.032) for i in range(20)))

    def test_manual_button_bypasses_echo_tail(self):
        p=BargeInPolicy('manual');p.playback(True,10);p.begin()
        for i in range(100):self.assertFalse(p.accept(.5,11+i*.032))
        p.playback(False,15);self.assertFalse(p.accept(.5,15.1));p.force(15.1);self.assertTrue(p.accept(.01,15.11))

if __name__=='__main__':unittest.main()
