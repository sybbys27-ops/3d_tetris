from ursina import *
from ursina.shaders import lit_with_shadows_shader
import random

app = Ursina()

# --- [수정] EditorCamera 객체를 직접 제어하도록 설정 ---
cam = EditorCamera()
cam.position = (5, 7.5, 5)   # 카메라가 공전할 기준점 (게임판 중앙)
cam.distance = 35            # 카메라와의 거리 (휠 조작 가능)
cam.rotation = (30, -30, 0)  # 초기 회전 각도설정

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

# 모서리 기둥 4개
pillars = [
    Entity(model='cube', scale=(0.1, 15, 0.1), position=(-0.5, 7.5, -0.5), color=color.dark_gray),
    Entity(model='cube', scale=(0.1, 15, 0.1), position=(9.5, 7.5, -0.5), color=color.dark_gray),
    Entity(model='cube', scale=(0.1, 15, 0.1), position=(-0.5, 7.5, 9.5), color=color.dark_gray),
    Entity(model='cube', scale=(0.1, 15, 0.1), position=(9.5, 7.5, 9.5), color=color.dark_gray),
]

# 상단 테두리 프레임
Entity(model='cube', scale=(10, 0.1, 0.1), position=(4.5, 15, -0.5), color=color.dark_gray)
Entity(model='cube', scale=(10, 0.1, 0.1), position=(4.5, 15, 9.5), color=color.dark_gray)
Entity(model='cube', scale=(0.1, 0.1, 10), position=(-0.5, 15, 4.5), color=color.dark_gray)
Entity(model='cube', scale=(0.1, 0.1, 10), position=(9.5, 15, 4.5), color=color.dark_gray)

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

score_text = Text(text=f'Score: {score}', position=(-0.85, 0.45), scale=2, color=color.cyan)
instructions = Text(
    text="Move: Arrows | Rotate: Q(X), W(Y), E(Z) | Drop: Space\nCamera View: 1(Quarter), 2(Front), 3(Top) | Mouse R-Click drag to rotate | Restart: R",
    position=(-0.85, -0.42), scale=1.3, color=color.white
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
    
    start_pos = (5, 14, 5)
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
            color=color.rgba(255, 255, 255, 0.15),
            position=offset,
            texture='white_cube'
        )
        ghost_cubes.append(g_cube)
        
    update_ghost()

def update_ghost():
    if not current_block or not ghost_parent:
        return
        
    # 가이드라인(고스트) 위치 업데이트
    target_y = current_block.y
    while True:
        next_y = target_y - 1
        test_pos = get_world_positions((current_block.x, next_y, current_block.z), current_block.local_points)
        if check_collision(test_pos):
            break
        target_y = next_y
        
    # 고스트 부모 위치 동기화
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
    
    for y in range(15):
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

def input(key):
    global current_block, game_over, cam
    
    # 1. 카메라 시점 전환은 게임오버나 블록 상태 상관없이 작동하도록 처리
    if key == '1': # 기본 쿼터뷰
        cam.position = (5, 7.5, 5)
        cam.distance = 35
        cam.rotation = (30, -30, 0)
    elif key == '2': # 정면 뷰
        cam.position = (5, 7.5, 5)
        cam.distance = 30
        cam.rotation = (0, 0, 0)
    elif key == '3': # 탑뷰
        cam.position = (5, 0, 5)
        cam.distance = 30
        cam.rotation = (90, 0, 0)

    # 2. 게임 오버 시 R키를 눌러 재시작 처리
    if game_over:
        if key == 'r':
            restart_game()
        return

    if not current_block:
        return

    dx, dz = 0, 0
    if key == 'left arrow': dx = -1
    if key == 'right arrow': dx = 1
    if key == 'up arrow': dz = 1
    if key == 'down arrow': dz = -1
    
    # 1. X/Z축 이동 조작
    if dx != 0 or dz != 0:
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
        target_y = current_block.y
        while True:
            next_y = target_y - 1
            test_pos = get_world_positions((current_block.x, next_y, current_block.z), current_block.local_points)
            if check_collision(test_pos):
                break
            target_y = next_y
        current_block.y = target_y
        lock_current_block()

new_block()
app.run()