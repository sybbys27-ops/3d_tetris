from ursina import *
from ursina.shaders import lit_with_shadows_shader, unlit_shader
import random

app = Ursina()

# Frame the board from the floor to the tallest newly spawned piece.
BOARD_LAYERS = 15
BOARD_CEILING = BOARD_LAYERS - 0.5
BOARD_CENTER = Vec3(4.5, 8.5, 4.5)
VIEWS = {'1': (32, -25, 0), '2': (0, 0, 0), '3': (90, 0, 0)}
cam = EditorCamera(position=BOARD_CENTER, move_speed=0, pan_speed=(0, 0),
                   rotate_around_mouse_hit=False)

def set_view(rotation):
    cam.position = BOARD_CENTER
    cam.rotation = rotation
    cam.smoothing_helper.rotation = rotation
    camera.z = cam.target_z = -36
    camera.orthographic = True
    # Leave space for the HUD and allow the view to fit narrow windows.
    aspect = app.win.get_x_size() / max(1, app.win.get_y_size())
    camera.fov = cam.target_fov = 27 / min(1, aspect)

set_view(VIEWS['1'])

# 2. 광원 설정
sun = DirectionalLight()
sun.look_at(Vec3(2, -4, 1))
sun.shadows = True

# 3. 게임 영역 경계 기둥들 (디자인 튜닝)
# 바닥 (10x10)
floor = Entity(
    model='cube',
    scale=(10, 0.5, 10),
    position=(4.5, -0.25, 4.5),
    texture='white_cube',
    color=color.gray,
    shader=lit_with_shadows_shader
)

# Mark the ten landing cells along each axis without affecting collisions.
for index in range(11):
    edge = index - 0.5
    Entity(model='cube', position=(edge, 0.012, 4.5),
           scale=(0.025, 0.015, 10), color=color.rgb(58, 68, 82))
    Entity(model='cube', position=(4.5, 0.012, edge),
           scale=(10, 0.015, 0.025), color=color.rgb(58, 68, 82))

# A ruler separates individual layers, with longer marks every five layers.
ruler_color = color.rgb(177, 197, 219)
ceiling_color = color.rgb(255, 196, 87)
for x in (-0.5, 9.5):
    for z in (-0.5, 9.5):
        Entity(model='cube', position=(x, BOARD_CEILING / 2, z),
               scale=(0.04, BOARD_CEILING, 0.04), color=ruler_color, shader=unlit_shader)

for layer in range(1, BOARD_LAYERS):
    tick_width = 0.85 if layer % 5 == 0 else 0.35
    Entity(model='cube', position=(-0.5 - tick_width / 2, layer - 0.5, -0.5),
           scale=(tick_width, 0.045, 0.07), color=ruler_color, shader=unlit_shader)

for edge in (-0.5, 9.5):
    Entity(model='cube', position=(4.5, BOARD_CEILING, edge),
           scale=(10, 0.075, 0.075), color=ceiling_color, shader=unlit_shader)
    Entity(model='cube', position=(edge, BOARD_CEILING, 4.5),
           scale=(0.075, 0.075, 10), color=ceiling_color, shader=unlit_shader)

# 4. 3D 테트리스 블록 형상 정의 (7개 형태)
SHAPES = [
    # I 모양
    [(0,0,0), (0,1,0), (0,2,0), (0,3,0)],
    # O 모양
    [(0,0,0), (1,0,0), (0,1,0), (1,1,0)],
    # T 모양
    [(0,0,0), (-1,0,0), (1,0,0), (0,1,0)],
    # L 모양
    [(0,0,0), (0,1,0), (0,2,0), (1,0,0)],
    # J 모양
    [(0,0,0), (0,1,0), (0,2,0), (-1,0,0)],
    # S 모양
    [(0,0,0), (1,0,0), (0,1,0), (-1,1,0)],
    # Z 모양
    [(0,0,0), (-1,0,0), (0,1,0), (1,1,0)]
]

COLORS = [color.cyan, color.yellow, color.magenta, color.orange, color.blue, color.green, color.red]

locked_blocks = {}
current_block = None
ghost_parent = None
ghost_cubes = []
game_over_uis = [] # 게임오버 UI들 담아둘 리스트

score = 0
game_over = False

score_text = Text(text=f'Score: {score}', position=window.top_left + Vec2(0.025, -0.045), scale=2, color=color.cyan)
height_text = Text(position=window.top_left + Vec2(0.025, -0.10), scale=1.4)

def update_stack_height():
    height = max((y + 1 for _, y, _ in locked_blocks), default=0)
    remaining = max(0, BOARD_LAYERS - height)
    height_text.text = f'Height: {height} / {BOARD_LAYERS}  |  {remaining} layers left'
    height_text.color = ceiling_color if remaining <= 3 else color.white
    return height

update_stack_height()

instructions = Text(
    text="Arrows: Move   Q / W / E: Rotate   Space: Drop\n1 / 2 / 3: View   Right drag: Orbit   Wheel: Zoom",
    origin=(0, 0), position=(0, -0.43), scale=1.1, color=color.white
)

def rotate_points_x(points):
    return [(x, -z, y) for x, y, z in points]

def rotate_points_y(points):
    return [(-z, y, x) for x, y, z in points]

def rotate_points_z(points):
    return [(-y, x, z) for x, y, z in points]

def get_world_positions(block_pos, local_points):
    bx, by, bz = block_pos
    return [(round(bx + lx), round(by + ly), round(bz + lz)) for lx, ly, lz in local_points]

def check_collision(positions):
    for x, y, z in positions:
        if x < 0 or x >= 10: return True
        if z < 0 or z >= 10: return True
        if y < 0: return True
        if (x, y, z) in locked_blocks:
            return True
    return False

def new_block():
    global current_block, game_over, ghost_parent, ghost_cubes
    
    # 다음 블록 생성 전 게임오버 체크
    # 스폰할 위치(5, 14, 5)에 이미 블록이 차 있으면 게임 오버
    shape_idx = random.randint(0, len(SHAPES) - 1)
    shape = SHAPES[shape_idx]
    block_color = COLORS[shape_idx]
    
    start_pos = (5, BOARD_LAYERS - 1, 5)
    test_pos = get_world_positions(start_pos, shape)
    if check_collision(test_pos):
        trigger_game_over()
        return

    # Pivot Entity 생성
    current_block = Entity(position=start_pos)
    current_block.local_points = shape
    current_block.color = block_color
    current_block.cubes = []

    # 실제 3D 큐브 조각 생성
    for offset in shape:
        cube = Entity(
            parent=current_block,
            model='cube',
            color=block_color,
            position=offset,
            texture='white_cube',
            shader=lit_with_shadows_shader
        )
        current_block.cubes.append(cube)

    # 고스트 블록 부모 생성
    if ghost_parent:
        destroy(ghost_parent)
    ghost_parent = Entity()
    ghost_cubes = []
    for offset in shape:
        g_cube = Entity(
            parent=ghost_parent,
            model='cube',
            color=Color(block_color.r, block_color.g, block_color.b, 0.55),
            scale=0.94,
            position=offset,
            texture='white_cube'
        )
        ghost_cubes.append(g_cube)
        
    update_ghost()

def landing_y(block):
    target_y = block.y
    while not check_collision(get_world_positions(
        (block.x, target_y - 1, block.z), block.local_points
    )):
        target_y -= 1
    return target_y

def update_ghost():
    if not current_block or not ghost_parent:
        return

    target_y = landing_y(current_block)
    ghost_parent.enabled = target_y < current_block.y
    ghost_parent.position = (current_block.x, target_y, current_block.z)

    # 고스트 자식 큐브 로컬 위치 동기화
    for i, offset in enumerate(current_block.local_points):
        ghost_cubes[i].position = offset

def trigger_game_over():
    global game_over, game_over_uis
    game_over = True
    u1 = Text(text='GAME OVER', origin=(0, 0), scale=5, color=color.red)
    u2 = Text(text=f'Final Score: {score}', origin=(0, 1.5), scale=2.5, color=color.yellow)
    u3 = Text(text='Press R to Restart | ESC to Exit', origin=(0, -2), scale=2, color=color.white)
    game_over_uis = [u1, u2, u3]

def restart_game():
    global score, game_over, game_over_uis, current_block, ghost_parent
    
    # 1. 고정된 블록 제거
    for cube in locked_blocks.values():
        destroy(cube)
    locked_blocks.clear()
    update_stack_height()

    # 2. 게임오버 UI 제거
    for ui in game_over_uis:
        destroy(ui)
    game_over_uis.clear()
    
    # 3. 진행 중이던 블록/고스트 제거
    if current_block:
        destroy(current_block)
        current_block = None
    if ghost_parent:
        destroy(ghost_parent)
        ghost_parent = None
        
    # 4. 상태 초기화
    score = 0
    score_text.text = f'Score: {score}'
    game_over = False
    
    # 5. 새 블록 스폰
    new_block()

def check_layer_clear():
    global score
    cleared_layers = []
    
    for y in range(BOARD_LAYERS):
        count = sum(1 for (wx, wy, wz) in locked_blocks.keys() if wy == y)
        if count == 100:  # 10x10 가득 찬 경우
            cleared_layers.append(y)
            
    if not cleared_layers:
        return
        
    score += len(cleared_layers) * 1000
    score_text.text = f"Score: {score}"
    
    # 꽉 찬 층 제거
    for y in cleared_layers:
        keys_to_remove = [k for k in locked_blocks.keys() if k[1] == y]
        for k in keys_to_remove:
            destroy(locked_blocks[k])
            del locked_blocks[k]
            
    # 그 위의 블록들 한 칸씩 내리기
    new_locked_blocks = {}
    for (wx, wy, wz), cube in locked_blocks.items():
        down_shift = sum(1 for cy in cleared_layers if cy < wy)
        if down_shift > 0:
            new_y = wy - down_shift
            cube.y = new_y
            new_locked_blocks[(wx, new_y, wz)] = cube
        else:
            new_locked_blocks[(wx, wy, wz)] = cube
            
    locked_blocks.clear()
    locked_blocks.update(new_locked_blocks)

fall_timer = 0

def update():
    global current_block, fall_timer, game_over
    
    if game_over:
        return
        
    if not current_block:
        new_block()
        return

    fall_timer += time.dt
    
    # 중력 작용 (0.8초마다 1칸씩)
    if fall_timer > 0.8:
        fall_timer = 0
        new_y = current_block.y - 1
        
        test_pos = get_world_positions((current_block.x, new_y, current_block.z), current_block.local_points)
        if check_collision(test_pos):
            # 바닥에 닿음 -> 블록 고정
            lock_current_block()
        else:
            current_block.y = new_y
            update_ghost()

def lock_current_block():
    global current_block, ghost_parent
    
    world_pos = get_world_positions(current_block.position, current_block.local_points)
    for i, (wx, wy, wz) in enumerate(world_pos):
        cube = current_block.cubes[i]
        cube.parent = scene
        cube.position = (wx, wy, wz)
        locked_blocks[(wx, wy, wz)] = cube
        
    destroy(current_block)
    current_block = None
    
    if ghost_parent:
        destroy(ghost_parent)
        ghost_parent = None
        
    # 레이어 클리어 체크
    check_layer_clear()
    if update_stack_height() > BOARD_LAYERS:
        trigger_game_over()

def input(key):
    if key in VIEWS:
        set_view(VIEWS[key])
        return

    # 2. 게임 오버 시 R키를 눌러 재시작 처리
    if game_over:
        if key == 'r':
            restart_game()
        return

    if not current_block:
        return

    if key in ('left arrow', 'right arrow', 'up arrow', 'down arrow'):
        # Snap screen directions to the nearest pair of board axes.
        right = camera.right
        if abs(right.x) >= abs(right.z):
            right_x, right_z = (1 if right.x >= 0 else -1), 0
        else:
            right_x, right_z = 0, (1 if right.z >= 0 else -1)
        dx, dz = {
            'left arrow': (-right_x, -right_z),
            'right arrow': (right_x, right_z),
            'up arrow': (-right_z, right_x),
            'down arrow': (right_z, -right_x),
        }[key]
        new_x = current_block.x + dx
        new_z = current_block.z + dz
        test_pos = get_world_positions((new_x, current_block.y, new_z), current_block.local_points)
        if not check_collision(test_pos):
            current_block.x = new_x
            current_block.z = new_z
            update_ghost()
            
    # 2. Q, W, E 3D 회전 조작
    rotated_points = None
    if key == 'q':  # X축 회전
        rotated_points = rotate_points_x(current_block.local_points)
    elif key == 'w':  # Y축 회전
        rotated_points = rotate_points_y(current_block.local_points)
    elif key == 'e':  # Z축 회전
        rotated_points = rotate_points_z(current_block.local_points)
        
    if rotated_points:
        test_pos = get_world_positions(current_block.position, rotated_points)
        if not check_collision(test_pos):
            current_block.local_points = rotated_points
            # 자식 큐브들 로컬 위치 갱신
            for i, offset in enumerate(rotated_points):
                current_block.cubes[i].position = offset
            update_ghost()

    # 3. Space 하드 드롭
    if key == 'space':
        current_block.y = landing_y(current_block)
        lock_current_block()

new_block()
app.run()
