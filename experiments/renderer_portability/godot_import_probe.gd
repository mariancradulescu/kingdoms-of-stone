extends SceneTree
# Test original OpenM2 export, no replacement meshes or textures.
func _initialize() -> void:
    var args = OS.get_cmdline_user_args()
    if args.size() != 2:
        quit(2)
        return
    var rows = JSON.parse_string(FileAccess.get_file_as_string(args[0]))
    var results: Array = []
    var failures: int = 0
    for row in rows:
        var doc = GLTFDocument.new()
        var state = GLTFState.new()
        var err = doc.append_from_file(row.path, state, 0, String(row.path).get_base_dir())
        var observed: Dictionary = {}
        var scene_ok = false
        if err == OK:
            observed = {"meshes":state.get_meshes().size(),
                "skins":state.get_skins().size(),
                "animations":state.get_animations().size(),
                "images":state.get_images().size(),
                "materials":state.get_materials().size()}
            var scene = doc.generate_scene(state, 30, false, false)
            if scene != null:
                scene_ok = true
                scene.free()
        var passed = err == OK and scene_ok
        for key in row.expected:
            if observed.get(key,-1) != row.expected[key]:
                passed = false
        if not passed:
            failures += 1
        results.append({"name":row.name,"error":err,"expected":row.expected,
            "observed":observed,"scene_created":scene_ok,"passed":passed})
    var output = FileAccess.open(args[1],FileAccess.WRITE)
    if output == null:
        quit(3)
        return
    output.store_string(JSON.stringify({"engine":Engine.get_version_info(),
        "test_fixture_only":true,"visual_parity_verified":false,
        "android_verified":false,"failures":failures,"files":results},"\t"))
    output.close()
    quit(0 if failures == 0 else 1)
