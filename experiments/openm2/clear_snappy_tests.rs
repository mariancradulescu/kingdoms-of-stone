
#[test]
fn kos_clear_snappy_interoperability_and_limits() {
    // Independent canonical raw Snappy representation of the literal "hello".
    let mut fixed=Vec::from(b"MCSP".as_slice());
    for n in [0u32,7,5] { fixed.extend_from_slice(&n.to_le_bytes()); }
    fixed.extend_from_slice(b"MCSP");
    fixed.extend_from_slice(b"\x05\x10hello");
    assert_eq!(container::decode("test",&fixed,&Keys::none(),KeyName::ItemProto).unwrap(),b"hello");
    let mut protected=fixed.clone();
    protected[4..8].copy_from_slice(&8u32.to_le_bytes());
    assert!(matches!(container::decode("test",&protected,&Keys::none(),KeyName::ItemProto),
        Err(FormatError::Unsupported{..})));
    let mut wrong_size=fixed.clone();
    wrong_size[12..16].copy_from_slice(&6u32.to_le_bytes());
    assert!(matches!(container::decode("test",&wrong_size,&Keys::none(),KeyName::ItemProto),
        Err(FormatError::WrongSize{..})));
    let mut huge=fixed.clone();
    huge[12..16].copy_from_slice(&u32::MAX.to_le_bytes());
    assert!(matches!(container::decode("test",&huge,&Keys::none(),KeyName::ItemProto),
        Err(FormatError::TooLarge{..})));
    for i in 0..fixed.len() {
        assert!(container::decode("test",&fixed[..i],&Keys::none(),KeyName::ItemProto).is_err());
    }
    let mut damaged=fixed.clone();
    damaged[21]=0xff;
    assert!(container::decode("test",&damaged,&Keys::none(),KeyName::ItemProto).is_err());
    println!("KOS_CLEAR_MCSP_CANONICAL_AND_NEGATIVE_PASS");
}

proptest! {
    #[test]
    fn kos_clear_snappy_roundtrip(data in prop::collection::vec(any::<u8>(),0..10000)) {
        let stream=snap::raw::Encoder::new().compress_vec(&data).unwrap();
        let mut bytes=b"MCSP".to_vec();
        for n in [0u32,stream.len() as u32,data.len() as u32] {
            bytes.extend_from_slice(&n.to_le_bytes());
        }
        bytes.extend_from_slice(b"MCSP");
        bytes.extend_from_slice(&stream);
        prop_assert_eq!(container::decode("test",&bytes,&Keys::none(),KeyName::ItemProto).unwrap(),data);
    }
}
