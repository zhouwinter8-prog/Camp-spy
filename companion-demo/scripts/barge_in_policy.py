"""Playback-aware debounce; this is an echo guard, not a replacement for AEC."""
PROFILES={
    # Keep echo protection, but don't blanket-ignore the first second of speech.
    # The microphone's first 250ms still calibrate a playback baseline; clear
    # near-field speech may interrupt during calibration when it dominates it.
    'speaker':{'hold_ms':360,'min_rms':.012,'ratio':2.2,'warm_ms':250,'tail_ms':180},
    'headphones':{'hold_ms':280,'min_rms':.008,'ratio':1.4,'warm_ms':0,'tail_ms':80},
    'manual':{'hold_ms':999999,'min_rms':1,'ratio':99,'warm_ms':0,'tail_ms':320},
}

class BargeInPolicy:
    def __init__(self,profile='speaker',start_ms=160):
        self.params=PROFILES[profile]
        self.profile=profile
        self.start_ms=start_ms
        self.playing=False
        self.warm_until=0
        self.tail_until=0
        self.baseline=.003
        self.strong_ms=0
        self.force_until=0

    def playback(self,active,now):
        if active==self.playing:
            return
        self.playing=active
        if active:
            self.warm_until=now+self.params['warm_ms']/1000
            self.baseline=.003
        else:
            self.tail_until=now+self.params['tail_ms']/1000

    def observe(self,rms,now):
        if self.playing:
            # Track the playback floor quickly so echo is not mistaken for speech.
            self.baseline=max(.003,self.baseline*.65+rms*.35)

    def begin(self):
        # Each VAD candidate must start with a fresh debounce window.
        self.strong_ms=0
        self.strong_ms=min(self.start_ms,self.params['hold_ms']/2)

    def end(self):
        self.strong_ms=0

    def accept(self,rms,now,frame_ms=32):
        if now<self.force_until:
            return True
        if not self.playing and now>=self.tail_until:
            return True
        if self.profile=='manual':
            return False
        threshold=max(self.params['min_rms'],self.baseline*self.params['ratio'])
        if self.playing and rms < threshold:
            self.strong_ms=0
            return False
        if self.playing and rms >= threshold and now < self.warm_until:
            # A strong near-field voice can cut through playback during calibration.
            self.strong_ms+=frame_ms
            return self.strong_ms>=self.params['hold_ms']
        if self.playing and rms < max(self.params['min_rms']*2,self.baseline*1.5):
            self.strong_ms=0
            return False
        if now<self.warm_until and rms < max(self.params['min_rms']*2,self.baseline*3):
            return False
        if rms>=threshold:
            self.strong_ms+=frame_ms
        else:
            self.strong_ms=max(0,self.strong_ms-frame_ms*2)
        return self.strong_ms>=self.params['hold_ms']

    def force(self,now):
        self.force_until=now+2
