
fn kos_typed_fixture(compression: Compression, bad: bool) -> Vec<u8> {
    kos_typed_fixture_variant(compression, bad, 0)
}
fn kos_typed_fixture_variant(compression: Compression, bad: bool, empty_case: u8) -> Vec<u8> {
    use MemberKind::*;
    let m = MemberDef::new;
    let mut l = Layouts::default();
    let header = l.add(vec![m("Format", UInt8),m("Degree", UInt8)]);
    let word = l.add(vec![m("UInt16",UInt16)]);
    let byte = l.add(vec![m("UInt8",UInt8)]);
    let real = l.add(vec![m("Real32",Real32)]);
    let wrapper = l.add(vec![m("CurveData",VariantReference)]);
    let track = l.add(vec![m("Name",String),m("PositionCurve",Inline).of(wrapper),
        m("OrientationCurve",Inline).of(wrapper),m("ScaleShearCurve",Inline).of(wrapper)]);
    let group = l.add(vec![m("Name",String),m("TransformTracks",ReferenceToArray).of(track)]);
    let anim = l.add(vec![m("Name",String),m("Duration",Real32),m("TimeStep",Real32),
        m("TrackGroups",ArrayOfReferences).of(group)]);
    let root = l.add(vec![m("Animations",ArrayOfReferences).of(anim)]);
    let num = |x: f64| Data::Numbers(vec![x]);
    let nums = |x: &[f64]| Data::Numbers(x.to_vec());
    let list = |ty, x: &[f64]| Data::Array(x.iter().map(|v| Node::new(ty,vec![num(*v)])).collect());
    let text = |s: &str| Data::Str(Some(s.as_bytes().to_vec()));
    let mut typed = |name: &str, fmt:u8, degree:u8, fields:Vec<MemberDef>, values:Vec<Data>| {
        let mut members=vec![m(&format!("CurveDataHeader_{name}"),Inline).of(header)];
        members.extend(fields);
        let ty=l.add(members);
        let mut data=vec![Data::Inline(vec![Node::new(header,vec![num(fmt.into()),num(degree.into())])])];
        data.extend(values);
        Data::Inline(vec![Node::new(wrapper,vec![Data::Variant(Some(Arc::new(Node::new(ty,data))))])])
    };
    let (degree, knots, controls): (u8, &[f64], &[f64]) = match empty_case {
        0 => (2, &[0.,1.], &[1.,2.,3.,4.,5.,6.]),
        1 => (0, &[], &[]),
        2 => (1, &[], &[]),
        3 => (0, &[], &[1.,2.,3.]),
        4 => (0, &[0.], &[]),
        5 => (0, &[-1.], &[1.,2.,3.]),
        6 => (1, &[1.,0.], &[1.,2.,3.,4.,5.,6.]),
        _ => unreachable!(),
    };
    let p0=typed("DaK32fC32f",if bad{99}else{1},degree,
        vec![m("Knots",ReferenceToArray).of(real),m("Controls",ReferenceToArray).of(real)],
        vec![list(real,knots),list(real,controls)]);
    let p1=typed("D3Constant32f",4,0,vec![m("Controls",Real32).array(3)],vec![nums(&[7.,8.,9.])]);
    let mut positions=vec![p0,p1];
    for (name,fmt,wide,scalar) in [
        ("D3K16uC16u",10,true,false),("D3K8uC8u",11,false,false),
        ("D3I1K16uC16u",17,true,true),("D3I1K8uC8u",18,false,true)]
    {
        let t=if wide{word}else{byte};
        let raw:&[f64]=if scalar{&[0.,2.,1.,4.]}else{&[0.,2.,1.,2.,3.,4.,5.,6.]};
        positions.push(typed(name,fmt,2,vec![m("OneOverKnotScaleTrunc",UInt16),
            m("ControlScales",Real32).array(3),m("ControlOffsets",Real32).array(3),
            m("KnotsControls",ReferenceToArray).of(t)],
            vec![num(0x4000 as f64),nums(&[1.,2.,-1.]),nums(&[10.,20.,30.]),list(t,raw)]));
    }
    let mut rotations=vec![typed("D4Constant32f",5,0,
        vec![m("Controls",Real32).array(4)],vec![nums(&[0.,0.,0.,1.])])];
    for (name,fmt,wide) in [("D4nK16uC15u",8,true),("D4nK8uC7u",9,false)] {
        let t=if wide{word}else{byte};
        let high=if wide{32768.}else{128.};
        let raw=[0.,2.,0.,high,high,high+high-1.,high,high];
        rotations.push(typed(name,fmt,2,vec![m("ScaleOffsetTableEntries",UInt16),
            m("OneOverKnotScale",Real32),m("KnotsControls",ReferenceToArray).of(t)],
            vec![num(0x7777 as f64),num(2.),list(t,&raw)]));
    }
    let identity=typed("DaIdentity",2,0,vec![m("Dimension",Int16)],vec![num(9.)]);
    let matrix=typed("DaConstant32f",3,0,vec![m("Controls",ReferenceToArray).of(real)],
        vec![list(real,&[2.,0.,0.,0.,3.,0.,0.,0.,4.])]);
    let tracks=positions.into_iter().enumerate().map(|(i,pos)|
        Node::new(track,vec![text(&format!("bone{i}")),pos,rotations[i%3].clone(),
            if i==0{matrix.clone()}else{identity.clone()}])).collect();
    let g=Arc::new(Node::new(group,vec![text("skeleton"),Data::Array(tracks)]));
    let a=Arc::new(Node::new(anim,vec![text("wait"),num(1.),num(1./60.),Data::Refs(vec![Some(g)])]));
    let root=Node::new(root,vec![Data::Refs(vec![Some(a)])]);
    kos_format7_envelope(write_file(&l,&root,compression).unwrap())
}

#[test]
fn kos_native_gr2_typed_format7_curves() {
    for compression in [Compression::None,Compression::Oodle1] {
        let bytes=kos_typed_fixture(compression,false);
        let parsed=Gr2::parse(&bytes).unwrap();
        let model=Gr2File::read(&parsed).unwrap();
        let tracks=&model.animations[0].track_groups[0].tracks;
        assert_eq!(tracks.len(),6);
        assert_eq!(tracks[0].position.knots,[0.,1.]);
        assert_eq!(tracks[0].position.controls,[1.,2.,3.,4.,5.,6.]);
        assert_eq!(tracks[1].position.controls,[7.,8.,9.]);
        for i in [2,3] {
            assert_eq!(tracks[i].position.knots,[0.,1.]);
            assert_eq!(tracks[i].position.controls,[11.,24.,27.,14.,30.,24.]);
        }
        for i in [4,5] {
            assert_eq!(tracks[i].position.controls,[11.,22.,29.,14.,28.,26.]);
        }
        assert_eq!(tracks[0].orientation.controls,[0.,0.,0.,1.]);
        for i in [1,2] {
            let r=&tracks[i].orientation;
            assert_eq!(r.knots,[0.,1.]);
            assert_eq!(&r.controls[..4],[0.,0.,0.,1.]);
            assert!((r.controls[4]-0.17677669).abs()<1e-6);
            assert!((r.controls[7]+0.98425098).abs()<1e-6);
        }
        assert_eq!(tracks[0].scale_shear.controls,[2.,0.,0.,0.,3.,0.,0.,0.,4.]);
        assert_eq!(tracks[1].scale_shear.controls,[1.,0.,0.,0.,1.,0.,0.,0.,1.]);
        let bad=kos_typed_fixture(compression,true);
        assert!(Gr2File::read(&Gr2::parse(&bad).unwrap()).is_err());
    }
    println!("KOS_NATIVE_GR2_TYPED_FORMAT7_CURVES_PASS");
}

#[test]
fn kos_native_gr2_empty_typed_component() {
    for compression in [Compression::None,Compression::Oodle1] {
        let bytes=kos_typed_fixture_variant(compression,false,1);
        let gr2=Gr2::parse(&bytes).unwrap();
        let model=Gr2File::read(&gr2).unwrap();
        let curve=&model.animations[0].track_groups[0].tracks[0].position;
        assert_eq!(curve.dimension,3);
        assert!(curve.knots.is_empty() && curve.controls.is_empty());
        let mut out=[4.,5.,6.];
        assert!(!curve.sample(0.5,&mut out));
        assert_eq!(out,[4.,5.,6.]);
        let animation=model.animations[0].to_animation();
        assert!(animation.track_groups[0].tracks[0].position.is_empty());
        for malformed in 2..=6 {
            let bytes=kos_typed_fixture_variant(compression,false,malformed);
            let gr2=Gr2::parse(&bytes).unwrap();
            assert!(Gr2File::read(&gr2).is_err(),"accepted malformed case {malformed}");
        }
    }
    println!("KOS_NATIVE_GR2_EMPTY_TYPED_COMPONENT_PASS");
}
