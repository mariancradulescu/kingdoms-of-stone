extends Node3D
## Presentation-only experiment. Never authoritative game state.

@onready var player: MeshInstance3D = $Player
@onready var camera: Camera3D = $Camera
var finger: int = -1
var origin: Vector2 = Vector2.ZERO
var direction: Vector2 = Vector2.ZERO
var reported_move: bool = false

func _ready() -> void:
    print("KOS_ANDROID_SCENE_READY")

func _input(event: InputEvent) -> void:
    if event is InputEventScreenTouch:
        if event.pressed and finger == -1 and event.position.x < get_viewport().get_visible_rect().size.x * 0.5:
            finger = event.index
            origin = event.position
            direction = Vector2.ZERO
        elif not event.pressed and event.index == finger:
            finger = -1
            direction = Vector2.ZERO
    elif event is InputEventScreenDrag and event.index == finger:
        var radius: float = maxf(1.0, get_viewport().get_visible_rect().size.x * 0.08)
        direction = ((event.position - origin) / radius).limit_length(1.0)

func _notification(what: int) -> void:
    if what == NOTIFICATION_APPLICATION_FOCUS_OUT or what == NOTIFICATION_APPLICATION_PAUSED:
        finger = -1
        direction = Vector2.ZERO

func _physics_process(delta: float) -> void:
    var previous: Vector3 = player.position
    var next: Vector3 = previous + Vector3(direction.x, 0.0, direction.y) * 4.0 * delta
    next.x = clampf(next.x, -9.0, 9.0)
    next.z = clampf(next.z, -9.0, 9.0)
    player.position = next
    camera.position += next - previous
    if next.distance_squared_to(previous) > 0.000001 and not reported_move:
        reported_move = true
        print("KOS_ANDROID_TOUCH_MOVEMENT")
