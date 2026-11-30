"""CPU open-vocabulary perception. Generic queries supplied by intent config."""
import io
import time

class ObjectDetector:

    def __init__(self, queries):
        import torch
        from ultralytics import YOLOWorld
        torch.set_num_threads(2)
        self.model = YOLOWorld('/opt/yolov8s-worldv2.pt')
        self.queries = queries
        self.model.set_classes(queries)

    def detect(self, jpeg, confidence=0.15):
        from PIL import Image
        start = time.time()
        im = Image.open(io.BytesIO(jpeg)).convert('RGB')
        result = self.model.predict(im, conf=confidence, imgsz=640, device='cpu', verbose=False)[0]
        objects = [dict(box=b.xyxy[0].tolist(), confidence=float(b.conf[0]), query=self.queries[int(b.cls[0])]) for b in result.boxes]
        return dict(objects=objects, seconds=time.time() - start)
