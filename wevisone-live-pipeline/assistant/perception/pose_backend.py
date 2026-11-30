"""Adapters for MMPose COCO-17 outputs and local RTMPose ONNX inference."""
from pathlib import Path
import sys
from assistant.config import ROOT
from assistant.perception.posture import normalize_people


def from_mmpose(result,image_size):
    predictions=result.get('predictions',[])
    if predictions and isinstance(predictions[0],list):predictions=predictions[0]
    rows=[]
    for row in predictions:
        points=row['keypoints'];scores=row['keypoint_scores']
        if hasattr(points,'tolist'):points=points.tolist()
        if hasattr(scores,'tolist'):scores=scores.tolist()
        box=row.get('bbox')
        if hasattr(box,'tolist'):box=box.tolist()
        if box and isinstance(box[0],(list,tuple)):box=box[0]
        rows.append(dict(keypoints=points,keypoint_scores=scores,bbox=box,track_id=row.get('track_id')))
    return normalize_people(rows,image_size)


class RTMPoseBackend:
    name='rtmpose-onnx-coco17'
    def __init__(self,model_dir=None):
        vendor=ROOT/'runtime/pose-deps'
        if vendor.is_dir():sys.path.insert(0,str(vendor))
        from rtmlib import Body
        folder=Path(model_dir or ROOT/'runtime/pose-models')
        det=folder/'det.onnx';pose=folder/'pose.onnx'
        if not det.is_file() or not pose.is_file():raise RuntimeError('Run python -X utf8 -m tools.setup_pose first')
        self.model=Body(det=str(det),det_input_size=(416,416),pose=str(pose),pose_input_size=(192,256),
                        to_openpose=False,backend='onnxruntime',device='cpu')

    def infer(self,jpeg):
        import cv2
        import numpy as np
        image=cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_COLOR)
        if image is None:raise ValueError('invalid image')
        points,scores=self.model(image)
        size=[image.shape[1],image.shape[0]]
        people=[dict(keypoints=p.tolist(),keypoint_scores=s.tolist()) for p,s in zip(points,scores)]
        return normalize_people(people,size),size


class MMPoseBackend:
    name='mmpose-inferencer-coco17'
    def __init__(self,pose2d,weights,det_model='whole_image'):
        from mmpose.apis import MMPoseInferencer
        self.model=MMPoseInferencer(pose2d=pose2d,pose2d_weights=weights,det_model=det_model,device='cpu')

    def infer(self,jpeg):
        import cv2
        import numpy as np
        image=cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_COLOR)
        if image is None:raise ValueError('invalid image')
        size=[image.shape[1],image.shape[0]]
        return from_mmpose(next(self.model(image,return_vis=False)),size),size
