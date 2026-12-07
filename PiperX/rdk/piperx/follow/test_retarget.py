#!/usr/bin/env python3
"""Retargeter 数学自检：不依赖相机和 MediaPipe。"""
import math
import sys

import numpy as np

from retarget import Retargeter, LIMITS


def make_pose(az_deg, elev_deg, flex_deg, side="right"):
    """按方位角/仰角/肘角合成一组 world landmarks。"""
    az = math.radians(az_deg)
    el = math.radians(elev_deg)
    # 竖直向下为 elev=-90；构造上臂单位向量
    # 水平分量沿 (sin az, 0, -cos az)，竖直分量 -sin(el)
    u = np.array([math.sin(az) * math.cos(el),
                  -math.sin(el),
                  -math.cos(az) * math.cos(el)])
    u = u / np.linalg.norm(u)
    S = np.array([0.2, 0.0, 0.0])
    E = S + 0.28 * u
    # 前臂：把上臂绕"垂直于 u 的水平轴"旋转 (180-flex)
    ref = np.array([0.0, 1.0, 0.0])
    axis = np.cross(u, ref)
    if np.linalg.norm(axis) < 1e-6:
        axis = np.array([1.0, 0.0, 0.0])
    axis = axis / np.linalg.norm(axis)
    th = math.radians(flex_deg)         # 上臂/前臂夹角 = 弯肘角度
    f = u * math.cos(th) + np.cross(axis, u) * math.sin(th)
    f = f / np.linalg.norm(f)
    W = E + 0.25 * f

    names = {"right": ("right_shoulder", "right_elbow", "right_wrist"),
             "left": ("left_shoulder", "left_elbow", "left_wrist")}[side]
    world = {n: (0.0, 0.0, 0.0, 1.0) for n in
             ("left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
              "left_wrist", "right_wrist")}
    world[names[0]] = (*S, 1.0)
    world[names[1]] = (*E, 1.0)
    world[names[2]] = (*W, 1.0)
    return {"world": world, "image": {}}


def main():
    rt = Retargeter(side="right", mirror=True, gain=(1, 1, 1), home=(0, 60, -60, 0, 0, 0))
    # 标定在中立位：手臂自然下垂略前、肘微弯
    for _ in range(5):
        rt.calibrate_add(rt.measure(make_pose(0, -60, 10)))
    print("neutral:", rt.calibrate_finish())

    cases = [
        ("中立位", 0, -60, 10),
        ("举到平举", 0, 0, 10),
        ("举过头", 0, 60, 10),
        ("向用户左侧摆 60°", 60, 0, 10),
        ("向用户右侧摆 60°", -60, 0, 10),
        ("弯肘 60°", 0, 0, 60),
        ("弯肘 100°", 0, 0, 100),
    ]
    print(f"{'case':<20}{'az':>7}{'elev':>7}{'flex':>7}   ->  joints (deg)")
    for name, az, el, fl in cases:
        m = rt.measure(make_pose(az, el, fl))
        j = rt.to_joints(m)
        ok = all(lo <= v <= hi for v, (lo, hi) in zip(j, LIMITS))
        print(f"{name:<20}{m['az']:7.1f}{m['elev']:7.1f}{m['flex']:7.1f}   ->  "
              + " ".join(f"{v:7.1f}" for v in j) + ("" if ok else "  ⚠️超限"))

    # 单调性检查
    j0 = rt.to_joints(rt.measure(make_pose(0, -60, 10)))
    j1 = rt.to_joints(rt.measure(make_pose(0, 0, 10)))
    assert j1[1] > j0[1], "举高手臂时 J2 应变大"
    jb = rt.to_joints(rt.measure(make_pose(0, 0, 100)))
    ja = rt.to_joints(rt.measure(make_pose(0, 0, 10)))
    assert jb[2] < ja[2], "弯肘时 J3 应变小"
    jl = rt.to_joints(rt.measure(make_pose(60, 0, 10)))
    jr = rt.to_joints(rt.measure(make_pose(-60, 0, 10)))
    assert (jl[0] - jr[0]) * (1 if rt.mirror else -1) < 0, "左右摆时 J1 应反号（镜像）"
    print("\n✅ 单调性/镜像方向检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
