extends SceneTree

func _initialize() -> void:
    var scene = load("res://world.tscn") as PackedScene
    if scene == null:
        quit(1)
        return
    var world = scene.instantiate()
    root.add_child.call_deferred(world)
    call_deferred("_verify", world)

func _verify(world: Node) -> void:
    if not is_instance_valid(world) or not world.is_inside_tree():
        quit(2)
        return
    if not world.get_node_or_null("Stone") is MeshInstance3D or not world.get_node_or_null("Player") is MeshInstance3D or not world.get_node_or_null("Camera") is Camera3D:
        quit(3)
        return
    print("KOS_GODOT_SCENE_PROBE_PASS")
    quit(0)
