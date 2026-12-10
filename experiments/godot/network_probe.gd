extends SceneTree
## Candidate wire-protocol smoke test. Local test fixture only, no live credentials.

func _initialize() -> void:
    call_deferred("_run")

func exchange(port: int, body: Dictionary) -> Dictionary:
    var peer := StreamPeerTCP.new()
    if peer.connect_to_host("127.0.0.1", port) != OK:
        return {}
    var deadline := Time.get_ticks_msec() + 3000
    while Time.get_ticks_msec() < deadline:
        peer.poll()
        if peer.get_status() == StreamPeerTCP.STATUS_CONNECTED:
            break
        if peer.get_status() == StreamPeerTCP.STATUS_ERROR:
            return {}
        await process_frame
    if peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
        return {}
    if peer.put_data((JSON.stringify(body) + "\n").to_utf8_buffer()) != OK:
        return {}
    var received := PackedByteArray()
    deadline = Time.get_ticks_msec() + 3000
    while Time.get_ticks_msec() < deadline:
        peer.poll()
        var available := peer.get_available_bytes()
        if available > 0:
            if received.size() + available > 1024:
                return {}
            var chunk := peer.get_data(available)
            if chunk[0] != OK:
                return {}
            received.append_array(chunk[1])
            if received.has(10):
                var raw := received.get_string_from_utf8()
                if not raw.ends_with("\n") or raw.count("\n") != 1:
                    return {}
                var parsed: Variant = JSON.parse_string(raw)
                peer.disconnect_from_host()
                return parsed if parsed is Dictionary else {}
        if peer.get_status() == StreamPeerTCP.STATUS_ERROR:
            return {}
        await process_frame
    return {}

func _run() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size() != 1 or not args[0].is_valid_int():
        quit(1)
        return
    var port := args[0].to_int()
    var rejected := await exchange(port, {"session":"fixture-a","command":"attack","target":"s","skill":"strike"})
    if rejected.get("ok", true) != false:
        quit(2)
        return
    var moved := await exchange(port, {"session":"fixture-a","command":"move","dx":500,"dz":0})
    if moved.get("ok", false) != true or moved.get("x", -1) != 500:
        quit(3)
        return
    var hit := await exchange(port, {"session":"fixture-a","command":"attack","target":"s","skill":"strike"})
    if hit.get("ok", false) != true or hit.get("hp", -1) != 0 or hit.get("reward", -1) != 100:
        quit(4)
        return
    var replay := await exchange(port, {"session":"fixture-a","command":"attack","target":"s","skill":"strike"})
    if replay != hit:
        quit(5)
        return
    var second := await exchange(port, {"session":"fixture-b","command":"attack","target":"s","skill":"strike"})
    if second.get("ok", true) != false:
        quit(6)
        return
    var forged := await exchange(port, {"session":"fixture-b","command":"forged","dx":1,"dz":0,"actor":"a"})
    if forged.get("ok", true) != false:
        quit(7)
        return
    print("KOS_GODOT_WIRE_PASS")
    quit(0)
