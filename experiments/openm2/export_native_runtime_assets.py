"""Reuse original graphical integration test assets only; no product art."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"crates/m2-cli/tests/play.rs"
s=p.read_text()
start=s.index("fn client(dir: &Dir) -> String {")
end=s.index("/// ["+chr(96)+"client"+chr(96)+"] with the English locale", start)
copy=s[start:end]
for old,new in [
    ("fn client(dir: &Dir)", "fn kos_runtime_client(dir: &Dir)"),
    ('base_position: Some([0, 0])', 'base_position: Some([960000, 270000])'),
    ('base: [0, 0]', 'base: [960000, 270000]'),
    ('metin2_map_test', 'm'),
    ('vnum: 102,', 'vnum: 1001,'),
]:
    assert old in copy, old
    copy=copy.replace(old,new)
p.write_text(s+"\n"+copy+'''
#[test]
fn kos_export_existing_runtime_assets() {
    let dir = Dir::new("kos-native-runtime");
    let client = kos_runtime_client(&dir);
    let out = std::env::var("KOS_NATIVE_ASSETS_OUT").unwrap();
    // Keep an independent direct import as an oracle, not the Android input.
    let direct = format!("{out}-direct");
    let output = openm2(&["assets","import","--client",&client,"--out",&direct]);
    assert!(output.status.success(), "{}{}", text(&output.stdout), text(&output.stderr));
    let output = openm2(&["assets","check",&direct]);
    assert!(output.status.success(), "{}{}", text(&output.stdout), text(&output.stderr));
    // Exercise the new source-bound pipeline on the actual upstream authored
    // archive fixture, not the preconverted asset folder. Keep its explicit
    // fixture-only classification in every report and artifact.
    let render_tool = std::env::var("KOS_REFERENCE_RENDER_TOOL").unwrap();
    let render_out = std::env::var("KOS_REFERENCE_RENDER_OUT").unwrap();
    // Zip the existing authored archive fixture, then exercise the same
    // safe staging route intended for an eligible locally acquired ZIP.
    let stage_tool = std::env::var("KOS_REFERENCE_STAGE_TOOL").unwrap();
    let staged = format!("{render_out}-staged");
    let staged_result = std::process::Command::new("python3")
        .arg("-c")
        .arg("import sys, zipfile, hashlib, subprocess; from pathlib import Path; c=Path(sys.argv[1]); z=Path(sys.argv[2]+'.zip'); files=sorted(p for p in (c/'pack').iterdir() if p.is_file() and p.suffix.lower() in ('.eix','.epk')); assert files; a=zipfile.ZipFile(z,'x'); [a.write(p,'Client/pack/'+p.name) for p in files]; a.close(); h=hashlib.sha256(z.read_bytes()).hexdigest(); subprocess.run([sys.executable,sys.argv[3],'--archive',str(z),'--out',sys.argv[2],'--sha256',h,'--provenance','Pinned upstream authored fixture'],check=True)")
        .arg(&client).arg(&staged).arg(stage_tool)
        .output().unwrap();
    assert!(staged_result.status.success(), "{}{}", text(&staged_result.stdout), text(&staged_result.stderr));
    assert!(text(&staged_result.stdout).contains("KOS_LOCAL_PACK_STAGED"));
    let staged_client = format!("{staged}/client");
    // The exported runtime-assets directory is consumed by the Android
    // package-and-entry job. Populate it solely from the staged ZIP input.
    let output = openm2(&["assets","import","--client",&staged_client,"--out",&out]);
    assert!(output.status.success(), "{}{}", text(&output.stdout), text(&output.stderr));
    let output = openm2(&["assets","check",&out]);
    assert!(output.status.success(), "{}{}", text(&output.stdout), text(&output.stderr));
    assert!(Path::new(&out).join("assets.toml").is_file());
    let equality = std::process::Command::new("python3")
        .arg("-c")
        .arg("import sys, hashlib; from pathlib import Path; inventory=lambda root: {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}; a=inventory(Path(sys.argv[1])); b=inventory(Path(sys.argv[2])); assert a and a==b, 'direct and ZIP-staged native assets differ'; print('KOS_ZIP_RUNTIME_BYTE_PARITY_PASS files='+str(len(b)))")
        .arg(&direct).arg(&out)
        .output().unwrap();
    assert!(equality.status.success(), "{}{}", text(&equality.stdout), text(&equality.stderr));
    assert!(text(&equality.stdout).contains("KOS_ZIP_RUNTIME_BYTE_PARITY_PASS"));
    print!("{}", text(&equality.stdout));
    std::fs::remove_dir_all(&direct).unwrap();
    let captured = std::process::Command::new("python3")
        .arg(render_tool).arg("--client").arg(&staged_client)
        .arg("--openm2").arg(env!("CARGO_BIN_EXE_openm2"))
        .arg("--out").arg(&render_out).arg("--map").arg("m")
        .args(["--source-kind","internal_fixture_only","--reference-version","upstream-test-only",
               "--provenance","Pinned OpenM2 authored archive fixture",
               "--size","640x360","--software"])
        .output().unwrap();
    assert!(captured.status.success(), "{}{}", text(&captured.stdout), text(&captured.stderr));
    assert!(text(&captured.stdout).contains("KOS_NATIVE_SOURCE_BOUND_MAP_RENDER_PASS internal_fixture_only"));
    assert!(Path::new(&render_out).join("frame.png").is_file());
    println!("KOS_SOURCE_BOUND_NATIVE_FIXTURE_RENDER_PASS");

    println!("KOS_EXISTING_NATIVE_RUNTIME_ASSET_EXPORT_PASS");
}

#[test]
fn kos_export_existing_runtime_assets_locale_zip() {
    let dir=Dir::new("kos-native-locale-zip");
    let client=client_with_skills(&dir);
    let source=Path::new(&client);
    let root=source.parent().unwrap();
    let staged=root.join("staged-locale");
    let result=std::process::Command::new("python3")
        .arg("-c")
        .arg("import sys, zipfile, hashlib, subprocess; from pathlib import Path; c=Path(sys.argv[1]); z=Path(sys.argv[2]+'.zip'); files=sorted(p for p in (c/'pack').iterdir() if p.is_file() and p.suffix.lower() in ('.eix','.epk')); assert files; a=zipfile.ZipFile(z,'x'); [a.write(p,'Client/pack/'+p.name) for p in files]; a.write(c/'locale.cfg','Client/locale.cfg'); a.close(); h=hashlib.sha256(z.read_bytes()).hexdigest(); subprocess.run([sys.executable,sys.argv[3],'--archive',str(z),'--out',sys.argv[2],'--sha256',h,'--provenance','Pinned upstream authored locale fixture'],check=True)")
        .arg(&client).arg(&staged).arg(std::env::var("KOS_REFERENCE_STAGE_TOOL").unwrap())
        .output().unwrap();
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let sc=staged.join("client");
    assert_eq!(std::fs::read(sc.join("locale.cfg")).unwrap(),std::fs::read(source.join("locale.cfg")).unwrap());
    let direct=root.join("direct-locale-assets");
    let from_zip=root.join("staged-locale-assets");
    for (input,output) in [(source,&direct),(sc.as_path(),&from_zip)] {
        let run=openm2(&["assets","import","--client",input.to_str().unwrap(),"--out",output.to_str().unwrap()]);
        assert!(run.status.success(),"{}{}",text(&run.stdout),text(&run.stderr));
        let check=openm2(&["assets","check",output.to_str().unwrap()]);
        assert!(check.status.success(),"{}{}",text(&check.stdout),text(&check.stderr));
    }
    let skills=std::fs::read(from_zip.join("skills.toml")).unwrap();
    assert_eq!(skills,std::fs::read(direct.join("skills.toml")).unwrap());
    assert!(String::from_utf8_lossy(&skills).contains("Flying Talisman"));
    let equality=std::process::Command::new("python3").arg("-c")
        .arg("import sys, hashlib; from pathlib import Path; inventory=lambda r:{p.relative_to(r).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in r.rglob('*') if p.is_file()}; a=inventory(Path(sys.argv[1])); b=inventory(Path(sys.argv[2])); assert a and a==b; print(len(a))")
        .arg(&direct).arg(&from_zip).output().unwrap();
    assert!(equality.status.success(),"{}{}",text(&equality.stdout),text(&equality.stderr));
    println!("KOS_ZIP_LOCALE_NATIVE_PARITY_PASS files={}",text(&equality.stdout).trim());
}


#[test]
fn kos_export_existing_runtime_assets_bgm_zip() {
    // Test-only generated audio, never game soundtrack or product content.
    let dir=Dir::new("kos-native-bgm-zip");
    let client=kos_runtime_client(&dir);
    let source=Path::new(&client);
    let root=source.parent().unwrap();
    let bgm=source.join("BGM");
    std::fs::create_dir(&bgm).unwrap();
    for (name,frequency) in [("login_window.mp3",440),("characterselect.mp3",550),("M2BG.MP3",660)] {
        let signal=format!("sine=frequency={frequency}:sample_rate=44100:duration=1");
        let run=std::process::Command::new("ffmpeg").args(["-nostdin","-v","error","-f","lavfi","-i",&signal,"-c:a","libmp3lame","-f","mp3"])
            .arg(bgm.join(name)).output().unwrap();
        assert!(run.status.success(),"{}",text(&run.stderr));
    }
    let staged=root.join("staged-bgm");
    let result=std::process::Command::new("python3").arg("-c")
        .arg("import sys, zipfile, hashlib, subprocess; from pathlib import Path; c=Path(sys.argv[1]); z=Path(sys.argv[2]+'.zip'); files=sorted(p for p in (c/'pack').iterdir() if p.is_file() and p.suffix.lower() in ('.eix','.epk')); assert files; a=zipfile.ZipFile(z,'x'); [a.write(p,'Client/pack/'+p.name) for p in files]; [a.write(p,'Client/BGM/'+p.name) for p in sorted((c/'BGM').iterdir())]; a.close(); h=hashlib.sha256(z.read_bytes()).hexdigest(); subprocess.run([sys.executable,sys.argv[3],'--archive',str(z),'--out',sys.argv[2],'--sha256',h,'--provenance','Test-only generated MP3 decoder fixture'],check=True)")
        .arg(&client).arg(&staged).arg(std::env::var("KOS_REFERENCE_STAGE_TOOL").unwrap())
        .output().unwrap();
    assert!(result.status.success(),"{}{}",text(&result.stdout),text(&result.stderr));
    let sc=staged.join("client");
    let direct=root.join("direct-bgm-assets");
    let from_zip=root.join("staged-bgm-assets");
    for (input,output) in [(source,&direct),(sc.as_path(),&from_zip)] {
        let run=openm2(&["assets","import","--client",input.to_str().unwrap(),"--out",output.to_str().unwrap()]);
        assert!(run.status.success(),"{}{}",text(&run.stdout),text(&run.stderr));
        let check=openm2(&["assets","check",output.to_str().unwrap()]);
        assert!(check.status.success(),"{}{}",text(&check.stdout),text(&check.stderr));
    }
    for (name,original) in [("login_window.mp3","login_window.mp3"),("characterselect.mp3","characterselect.mp3"),("m2bg.mp3","M2BG.MP3")] {
        let bytes=std::fs::read(bgm.join(original)).unwrap();
        assert_eq!(std::fs::read(sc.join("BGM").join(name)).unwrap(),bytes);
        assert_eq!(std::fs::read(direct.join("bgm").join(name)).unwrap(),bytes);
        assert_eq!(std::fs::read(from_zip.join("bgm").join(name)).unwrap(),bytes);
    }
    let manifest=std::fs::read_to_string(from_zip.join("assets.toml")).unwrap();
    for name in ["login_window.mp3","characterselect.mp3","m2bg.mp3"] {
        assert!(manifest.contains(name));
    }
    println!("KOS_ZIP_BGM_NATIVE_DECODE_PARITY_PASS tracks=3");
}

''')
