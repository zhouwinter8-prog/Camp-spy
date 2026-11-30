import time

class PPRecognizer:

    def load(self):
        print('STARTUP cpu_container_enter', time.time(), flush=True)
        from rapidocr_onnxruntime import RapidOCR
        import cv2
        from concurrent.futures import ThreadPoolExecutor
        cv2.setNumThreads(1)
        self.engines = [RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1, det_limit_side_len=960, det_limit_type='max') for _ in range(2)]
        import queue
        self.available = queue.Queue()
        for engine in self.engines: self.available.put(engine)
        # RapidOCR 1.4.4 ignores limit_side_len for limit_type=max and selects
        # 2000 for a 1920 input. Supply the configured bounded detector transform;
        # the library still extracts recognition crops from the full original.
        from rapidocr_onnxruntime.ch_ppocr_det.utils import DetPreProcess
        for engine in self.engines:
            detector=engine.text_det
            detector.get_preprocess=lambda max_wh,d=detector: DetPreProcess(960,'max',d.mean,d.std)
        self.engine = self.engines[0]
        self.pool = ThreadPoolExecutor(max_workers=2)

    def warmup(self):
        import numpy as np
        probe=self.engine.text_det.get_preprocess(1920)(np.zeros((1080,1920,3),dtype=np.uint8))
        return {'ready': True,'detector_tensor_shape':list(probe.shape),'recognition_source_width':1920}

    def scan_many(self, jpegs, seeds=()):
        import cv2
        import numpy as np
        results = []
        # A fixed pair of independent recognizers avoids shared mutable OCR state.
        scans = []
        for offset in range(0,len(jpegs),2):
            group = jpegs[offset:offset+2]
            futures = [self.pool.submit(self.scan_available,jpeg) for i,jpeg in enumerate(group)]
            scans.extend(f.result() for f in futures)
        for jpeg,result in zip(jpegs,scans):
            objects = self.track(jpeg,seeds)
            result['objects'] = objects
            results.append(result)
        return results

    def track(self,jpeg,seeds=()):
        import cv2
        import numpy as np
        image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        source_shape=image.shape
        scale=min(1.,960/max(image.shape))
        if scale<1:image=cv2.resize(image,None,fx=scale,fy=scale)
        objects = []
        for seed in seeds:
            reference = cv2.imdecode(np.frombuffer(seed['jpeg'], dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
            if reference.shape != source_shape:
                continue
            if scale<1:reference=cv2.resize(reference,None,fx=scale,fy=scale)
            x1,y1,x2,y2=[v*scale for v in seed['box']]
            mask=np.zeros(reference.shape,dtype=np.uint8)
            margin=max(8,min(x2-x1,y2-y1)*.2)
            mask[max(0,int(y1-margin)):int(y2+margin),max(0,int(x1-margin)):int(x2+margin)]=255
            points=cv2.goodFeaturesToTrack(reference,maxCorners=100,qualityLevel=.01,minDistance=4,mask=mask)
            if points is None or len(points)<6:continue
            moved,status,_=cv2.calcOpticalFlowPyrLK(reference,image,points,None,winSize=(31,31),maxLevel=4)
            if moved is None:continue
            returned,back_status,_=cv2.calcOpticalFlowPyrLK(image,reference,moved,None,winSize=(31,31),maxLevel=4)
            if returned is None:continue
            valid=(status.ravel()==1)&(back_status.ravel()==1)&(np.linalg.norm(points-returned,axis=2).ravel()<1.5)
            if valid.sum()<6:continue
            transform,inliers=cv2.estimateAffinePartial2D(points[valid],moved[valid],method=cv2.RANSAC,ransacReprojThreshold=2)
            if transform is None or inliers.sum()<6 or inliers.mean()<.65:continue
            ratio=float(np.linalg.norm(transform[:,0]))
            if not .8<ratio<1.25:continue
            corners=np.array([[x1,y1,1],[x2,y1,1],[x2,y2,1],[x1,y2,1]])@transform.T
            low=corners.min(axis=0);high=corners.max(axis=0)
            bounds=[max(0,low[0]),max(0,low[1]),min(image.shape[1],high[0]),min(image.shape[0],high[1])]
            if min(bounds[2]-bounds[0],bounds[3]-bounds[1])<5:continue
            objects.append(dict(kind='object',query=seed['query'],confidence=float(inliers.mean()),box=[float(v/scale) for v in bounds],cpu_tracked=True,reference_track_id=seed.get('track_id')))
        return objects

    def track_sequence(self,frames,seeds=()):
        """Follow adjacent observations instead of jumping across camera motion."""
        active=[dict(s) for s in seeds];results=[]
        for frame in frames:
            before=[s for s in active if s.get('frame_id',-1)<frame['frame_id']]
            future=[s for s in active if s.get('frame_id',-1)>=frame['frame_id']]
            objects=self.track(frame['jpeg'],before) if before else []
            active=future+[dict(track_id=o['reference_track_id'],query=o['query'],box=o['box'],frame_id=frame['frame_id'],jpeg=frame['jpeg']) for o in objects]
            results.append(dict(frame_id=frame['frame_id'],source_ts=frame['source_ts'],objects=objects))
            if not active:break
        return results

    def decode(self,jpeg):
        import cv2
        import numpy as np
        im=cv2.imdecode(np.frombuffer(jpeg,dtype=np.uint8),cv2.IMREAD_COLOR)
        return im, im.shape[1], im.shape[0]

    def scan_available(self, jpeg):
        engine = self.available.get()
        try: return self.scan(jpeg, engine)
        finally: self.available.put(engine)

    def scan(self, jpeg, engine=None):
        started = time.time()
        engine = engine or self.engine
        decoded_at = time.time()
        im, width, height = self.decode(jpeg)
        decode_s = time.time()-decoded_at
        rows, elapsed = engine(im)
        texts = [dict(text=r[1], confidence=float(r[2]), box=[float(min((p[0] for p in r[0]))), float(min((p[1] for p in r[0]))), float(max((p[0] for p in r[0]))), float(max((p[1] for p in r[0])))]) for r in rows or []]
        candidates = sorted([r for r in texts if r['confidence'] < 0.82 and len(r['text']) >= 2], key=lambda r: r['confidence'])[:2]
        if candidates:
            import cv2
            import numpy as np
            for row in candidates:
                x1, y1, x2, y2 = map(int, row['box'])
                crop = im[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
                if not crop.size:
                    continue
                result, _ = engine(cv2.flip(crop, 1), use_det=False, use_cls=False)
                if result and isinstance(result[0][0], str):
                    text, confidence = (result[0][0], float(result[0][1]))
                    row['mirror_check'] = dict(text=text, confidence=confidence)
                    row['reflection'] = confidence >= 0.9 and confidence - row['confidence'] >= 0.18
        return dict(started_at=started, finished_at=time.time(), elapsed=elapsed, decode_s=decode_s, detector_side=960, texts=texts, input_size=[width,height], coordinate_size=[width,height], coordinate_space="original")
