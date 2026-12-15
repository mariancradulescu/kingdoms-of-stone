#!/usr/bin/env python3
"""Shared camera-gesture math, used by Android input and tested on the host."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"crates/m2-cli/src/play.rs"
s=p.read_text()
anchor="struct PlayWindow<'c, 'a> {"
if s.count(anchor)!=1:
    raise ValueError("unexpected play input boundary")
s=s.replace(anchor,r'''
// Camera deltas use physical input pixels, divided by UI scale for consistent
// sensitivity. All camera movement remains local, with no gameplay command.
#[cfg(any(test,target_os="android"))]
fn kos_camera_drag(from: PhysicalPosition<f64>,to: PhysicalPosition<f64>,
    scale:f64)->(f32,f32) {
    let scale=scale.max(0.5);
    ((-(to.x-from.x)/scale) as f32 * TURN,((to.y-from.y)/scale) as f32 * TURN)
}

#[cfg(any(test,target_os="android"))]
fn kos_camera_pinch(old_a:PhysicalPosition<f64>,old_b:PhysicalPosition<f64>,
    a:PhysicalPosition<f64>,b:PhysicalPosition<f64>,scale:f64)->(f32,f32,f32) {
    let center=|p:PhysicalPosition<f64>,q:PhysicalPosition<f64>|
        PhysicalPosition::new((p.x+q.x)/2.0,(p.y+q.y)/2.0);
    let distance=|p:PhysicalPosition<f64>,q:PhysicalPosition<f64>|
        (p.x-q.x).hypot(p.y-q.y);
    let (yaw,pitch)=kos_camera_drag(center(old_a,old_b),center(a,b),scale);
    let before=distance(old_a,old_b);
    let after=distance(a,b);
    // Ignore near-coincident touches; bound an individual event's zoom.
    let zoom=if before>=8.0 && after>=8.0 {
        (before/after).clamp(0.5,2.0) as f32
    } else { 1.0 };
    (yaw,pitch,zoom)
}

#[cfg(test)]
#[test]
fn kos_native_mobile_camera_math() {
    let p=|x,y|PhysicalPosition::new(x,y);
    let (yaw,pitch)=kos_camera_drag(p(20.0,20.0),p(40.0,30.0),2.0);
    assert!((yaw+10.0*TURN).abs()<0.00001);
    assert!((pitch-5.0*TURN).abs()<0.00001);
    let (yaw,pitch,zoom)=kos_camera_pinch(p(10.0,30.0),p(30.0,30.0),
        p(0.0,30.0),p(40.0,30.0),1.0);
    assert_eq!((yaw,pitch,zoom),(0.0,0.0,0.5));
    let (yaw,pitch,zoom)=kos_camera_pinch(p(10.0,30.0),p(30.0,30.0),
        p(20.0,35.0),p(40.0,35.0),1.0);
    assert!((yaw+10.0*TURN).abs()<0.00001);
    assert!((pitch-5.0*TURN).abs()<0.00001);
    assert_eq!(zoom,1.0);
    assert_eq!(kos_camera_pinch(p(0.0,0.0),p(1.0,1.0),
        p(0.0,0.0),p(100.0,100.0),1.0).2,1.0);
    println!("KOS_NATIVE_MOBILE_CAMERA_MATH_PASS");
}

'''+anchor,1)
p.write_text(s)
