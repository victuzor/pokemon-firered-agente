// Included by overworld.c in the sprint build. The largest map in this sprint is Viridian Forest.
#define AGENT_MAX_CELLS 3726
#define AGENT_UNVISITED 0xFFFF
#define AGENT_CLOSED 0x80
#define AGENT_PATH_LIMIT 256

EWRAM_DATA u8 gAgentConfirm = 0;
EWRAM_DATA u16 gAgentStarterSpecies = 0;
EWRAM_DATA u8 gAgentStarterLevel = 0;
EWRAM_DATA u8 gAgentParcel = 0;
EWRAM_DATA u8 gAgentPokedex = 0;
EWRAM_DATA u8 gAgentReachedPewter = 0;
EWRAM_DATA u8 gAgentBadge = 0;
EWRAM_DATA u8 gAgentWaterGun = 0;
EWRAM_DATA u8 gAgentWaterPp = 0;
EWRAM_DATA u16 gAgentBrockTurn = 0;
EWRAM_DATA u16 gAgentBrockTarget = 0;
EWRAM_DATA u32 gAgentBrockScore = 0;
EWRAM_DATA u8 gAgentBubble = 0;
EWRAM_DATA u8 gAgentTraining = 0;
EWRAM_DATA u8 gAgentHealing = 0;
EWRAM_DATA u8 gAgentHp = 0;
EWRAM_DATA u8 gAgentMaxHp = 0;
EWRAM_DATA u8 gAgentRivalDone = 0;
EWRAM_DATA u8 gAgentBattleOutcome = 0;
EWRAM_DATA u16 gAgentBattleMove = 0;

struct AgentStarter
{
    u8 ballX;
    u8 rockMultiplier;
    u8 firstEffectiveLevel;
};

static u8 AgentStarterBallX(void)
{
    // Compare early same-type damaging moves against Brock's Rock/Ground team.
    static const struct AgentStarter starters[] = {
        {8, 4, 10}, // Bulbasaur: Vine Whip
        {9, 4, 7},  // Squirtle: Bubble
        {10, 0, 0}, // Charmander: no qualifying Fire move
    };
    unsigned int i, best = 0;
    for (i = 1; i < ARRAY_COUNT(starters); ++i)
    {
        if (starters[i].rockMultiplier > starters[best].rockMultiplier ||
            (starters[i].rockMultiplier == starters[best].rockMultiplier &&
             starters[i].firstEffectiveLevel < starters[best].firstEffectiveLevel))
            best = i;
    }
    return starters[best].ballX;
}

static EWRAM_DATA u8 sAgentPath[AGENT_PATH_LIMIT] = {0};
static EWRAM_DATA u16 sAgentPathLength = 0;

static const s8 sAgentDx[] = {0, 1, 0, -1};
static const s8 sAgentDy[] = {-1, 0, 1, 0};
static const u16 sAgentKeys[] = {DPAD_UP, DPAD_RIGHT, DPAD_DOWN, DPAD_LEFT};

static int AgentDistance(int x, int y, int targetX, int targetY)
{
    return (abs(targetX - x) + abs(targetY - y) + 1) / 2;
}

// Trainer sight lines are derived from map objects, including off-screen trainers.
static void AgentMarkTrainerSight(u8 *risk, int width, int height)
{
    const struct ObjectEventTemplate *trainer = gMapHeader.events->objectEvents;
    int i, distance, x, y;
    memset(risk, 0, width * height);
    for (i = 0; i < gMapHeader.events->objectEventCount; ++i, ++trainer)
    {
        if (trainer->kind != 0 || !trainer->objUnion.normal.trainerType)
            continue;
        for (distance = 1; distance <= trainer->objUnion.normal.trainerRange_berryTreeId; ++distance)
        {
            x = trainer->x;
            y = trainer->y;
            switch (trainer->objUnion.normal.movementType)
            {
            case MOVEMENT_TYPE_FACE_LEFT: x -= distance; break;
            case MOVEMENT_TYPE_FACE_RIGHT: x += distance; break;
            case MOVEMENT_TYPE_FACE_UP: y -= distance; break;
            case MOVEMENT_TYPE_FACE_DOWN: y += distance; break;
            case MOVEMENT_TYPE_FACE_DOWN_AND_UP:
                if (y + distance < height)
                    risk[(y + distance) * width + x] |= 1;
                y -= distance;
                break;
            default: continue;
            }
            if (x >= 0 && x < width && y >= 0 && y < height)
                risk[y * width + x] |= 1;
        }
    }
    trainer = gMapHeader.events->objectEvents;
    for (i = 0; i < gMapHeader.events->objectEventCount; ++i, ++trainer)
    {
        if (trainer->kind == 0 && trainer->objUnion.normal.trainerType &&
            trainer->x >= 0 && trainer->x < width && trainer->y >= 0 && trainer->y < height)
            risk[trainer->y * width + trainer->x] = 2;
    }
}

// Each A* node inherits the first button on its lowest-cost path.
static u16 AgentFirstStep(int x, int y, int targetX, int targetY, u16 *distance, u8 *first, u16 *open, const u8 *risk)
{
    int width = gMapHeader.mapLayout->width;
    int height = gMapHeader.mapLayout->height;
    int cells = width * height;
    int i, current, score, best, dir, next, nx, ny, cost, openCount = 1, bestIndex = 0;
    int origin = y * width + x;
    if (width <= 0 || height <= 0 || cells > AGENT_MAX_CELLS ||
        x < 0 || x >= width || y < 0 || y >= height ||
        targetX < 0 || targetX >= width || targetY < 0 || targetY >= height)
        return 0;
    for (i = 0; i < cells; ++i)
    {
        distance[i] = AGENT_UNVISITED;
        first[i] = 0;
    }
    distance[y * width + x] = 0;
    open[0] = y * width + x;
    for (;;)
    {
        current = -1;
        best = 0x7FFF;
        for (i = 0; i < openCount; ++i)
        {
            next = open[i];
            score = distance[next] + AgentDistance(next % width, next / width, targetX, targetY);
            if (score < best)
            {
                best = score;
                current = next;
                bestIndex = i;
            }
        }
        if (current < 0)
            return 0;
        if (current == targetY * width + targetX)
        {
            if (risk == NULL)
                return distance[current] ? sAgentKeys[first[current]] : 0;
            sAgentPathLength = 0;
            while (current != origin && sAgentPathLength < AGENT_PATH_LIMIT)
            {
                dir = first[current] & ~AGENT_CLOSED;
                sAgentPath[sAgentPathLength++] = dir;
                nx = current % width - sAgentDx[dir];
                ny = current / width - sAgentDy[dir];
                if (dir == 2 && MetatileBehavior_IsJumpSouth(MapGridGetMetatileBehaviorAt(nx + MAP_OFFSET, ny + MAP_OFFSET)))
                    --ny;
                current = ny * width + nx;
            }
            if (current != origin || !sAgentPathLength)
            {
                sAgentPathLength = 0;
                return 0;
            }
            return sAgentKeys[sAgentPath[--sAgentPathLength]];
        }
        open[bestIndex] = open[--openCount];
        first[current] |= AGENT_CLOSED;
        for (dir = 0; dir < 4; ++dir)
        {
            nx = current % width + sAgentDx[dir];
            ny = current / width + sAgentDy[dir];
            if (nx < 0 || nx >= width || ny < 0 || ny >= height)
                continue;
            if (dir == 2 && MetatileBehavior_IsJumpSouth(MapGridGetMetatileBehaviorAt(nx + MAP_OFFSET, ny + MAP_OFFSET)))
                ++ny;
            if (ny >= height)
                continue;
            next = ny * width + nx;
            if (risk != NULL && risk[next] == 2)
                continue;
            cost = MetatileBehavior_IsPokeGrass(MapGridGetMetatileBehaviorAt(nx + MAP_OFFSET, ny + MAP_OFFSET)) ? 8 : 1;
            if (risk != NULL && risk[next])
                cost += 100;
            if ((first[next] & AGENT_CLOSED) || distance[next] <= distance[current] + cost ||
                MapGridGetCollisionAt(nx + MAP_OFFSET, ny + MAP_OFFSET) ||
                GetObjectEventIdByXY(nx + MAP_OFFSET, ny + MAP_OFFSET) != OBJECT_EVENTS_COUNT)
                continue;
            if (distance[next] == AGENT_UNVISITED)
                open[openCount++] = next;
            distance[next] = distance[current] + cost;
            first[next] = (risk == NULL && distance[current]) ? (first[current] & ~AGENT_CLOSED) : dir;
        }
    }
}

// Use the available doors to the next map, selecting the nearest entrance.
static bool8 AgentWarpTarget(int map, int x, int y, u16 direction, int *targetX, int *targetY)
{
    int i, candidateX, candidateY, cost, best = 0x7FFF;
    const struct WarpEvent *warp = gMapHeader.events->warps;
    for (i = 0; i < gMapHeader.events->warpCount; ++i, ++warp)
    {
        if (((warp->mapGroup << 8) | warp->mapNum) != map)
            continue;
        candidateX = warp->x;
        candidateY = warp->y;
        if (direction == DPAD_UP &&
            MapGridGetCollisionAt(candidateX + MAP_OFFSET, candidateY + MAP_OFFSET))
            ++candidateY;
        cost = abs(candidateX - x) + abs(candidateY - y);
        if (cost < best)
        {
            *targetX = candidateX;
            *targetY = candidateY;
            best = cost;
        }
    }
    return best != 0x7FFF;
}

// Walk to a grass tile other than the current one to produce an encounter.
static void AgentGrassTarget(int x, int y, int *targetX, int *targetY)
{
    int gx, gy, distance, best = 0x7FFF;
    *targetX = x;
    *targetY = y;
    for (gy = 0; gy < gMapHeader.mapLayout->height; ++gy)
    {
        for (gx = 0; gx < gMapHeader.mapLayout->width; ++gx)
        {
            distance = abs(gx - x) + abs(gy - y);
            if (distance && distance < best &&
                !MapGridGetCollisionAt(gx + MAP_OFFSET, gy + MAP_OFFSET) &&
                MetatileBehavior_IsPokeGrass(MapGridGetMetatileBehaviorAt(gx + MAP_OFFSET, gy + MAP_OFFSET)))
            {
                *targetX = gx;
                *targetY = gy;
                best = distance;
            }
        }
    }
}

static void AgentObserveParty(void)
{
    struct Pokemon *mon = &gPlayerParty[0];
    int i;
    gAgentHp = GetMonData(mon, MON_DATA_HP);
    gAgentMaxHp = GetMonData(mon, MON_DATA_MAX_HP);
    gAgentBubble = FALSE;
    gAgentWaterGun = FALSE;
    gAgentWaterPp = 0;
    for (i = 0; i < MAX_MON_MOVES; ++i)
    {
        u16 move = GetMonData(mon, MON_DATA_MOVE1 + i);
        if (move == MOVE_BUBBLE)
            gAgentBubble = TRUE;
        if (move == MOVE_WATER_GUN)
        {
            gAgentWaterGun = TRUE;
            gAgentWaterPp = GetMonData(mon, MON_DATA_PP1 + i);
        }
    }
    if (gAgentHp * 5 <= gAgentMaxHp * 3 || GetMonData(mon, MON_DATA_PP1) <= 4 ||
        GetMonData(mon, MON_DATA_STATUS) || (gAgentWaterGun && gAgentWaterPp <= 4))
        gAgentHealing = TRUE;
}

static u16 AgentFieldKeys(void)
{
    static EWRAM_DATA s16 lastX = 0, lastY = 0;
    static EWRAM_DATA int lastMap = 0;
    static EWRAM_DATA s16 plannedX = 0, plannedY = 0;
    static EWRAM_DATA u16 held = 0;
    s16 x, y;
    int targetX, targetY, nextMap = -1;
    int cells;
    u16 *distance;
    u8 *first, *risk;
    u16 exitKey = 0;
    bool8 interact = FALSE;
    void *workspace;
    int map = (gSaveBlock1Ptr->location.mapGroup << 8) | gSaveBlock1Ptr->location.mapNum;
    gAgentConfirm = FALSE;
    gAgentBadge = FlagGet(FLAG_BADGE01_GET);
    if (map == MAP_PEWTER_CITY)
        gAgentReachedPewter = TRUE;
    gAgentParcel = CheckBagHasItem(ITEM_OAKS_PARCEL, 1);
    gAgentPokedex = FlagGet(FLAG_SYS_POKEDEX_GET);
    gAgentRivalDone = FlagGet(FLAG_BEAT_RIVAL_IN_OAKS_LAB);
    if (gAgentPokedex && gPlayerPartyCount)
        AgentObserveParty();
    if (ArePlayerFieldControlsLocked())
    {
        gAgentConfirm = (gPlayerPartyCount && !gAgentRivalDone &&
                         VarGet(VAR_MAP_SCENE_PALLET_TOWN_PROFESSOR_OAKS_LAB) < 3) ? 2 : 1;
        lastMap = -1;
        sAgentPathLength = 0;
        return 0;
    }
    PlayerGetDestCoords(&x, &y);
    x -= MAP_OFFSET;
    y -= MAP_OFFSET;
    if (gAgentBadge)
        return 0;
    gAgentTraining = gAgentPokedex && !gAgentHealing &&
                     ((map == MAP_ROUTE1 && !gAgentBubble) ||
                      (map == MAP_ROUTE2 && gAgentReachedPewter && y >= 0 && y < 13 && !gAgentWaterGun));
    switch (map)
    {
    case MAP_PALLET_TOWN_PLAYERS_HOUSE_2F:
        targetX = 10; targetY = 2; exitKey = DPAD_LEFT;
        break;
    case MAP_PALLET_TOWN_PLAYERS_HOUSE_1F:
        targetX = 4; targetY = 8; exitKey = DPAD_DOWN;
        break;
    case MAP_PALLET_TOWN:
        targetX = gAgentParcel ? 16 : 12;
        targetY = gAgentParcel ? 14 : (gPlayerPartyCount ? 0 : 1);
        exitKey = gPlayerPartyCount ? DPAD_UP : 0;
        break;
    case MAP_PALLET_TOWN_PROFESSOR_OAKS_LAB:
        if (!gPlayerPartyCount)
        {
            targetX = AgentStarterBallX(); targetY = 5; interact = TRUE;
        }
        else if (gAgentParcel)
        {
            targetX = 6; targetY = 4; interact = TRUE;
        }
        else
        {
            targetX = 6; targetY = 12; exitKey = DPAD_DOWN;
        }
        break;
    case MAP_ROUTE1:
        if (gAgentTraining)
            AgentGrassTarget(x, y, &targetX, &targetY);
        else
        {
            targetX = 12; targetY = gAgentParcel ? 39 : 0;
            exitKey = gAgentParcel ? DPAD_DOWN : DPAD_UP;
        }
        break;
    case MAP_VIRIDIAN_CITY:
        if (gAgentPokedex && gAgentBubble && gAgentHp < gAgentMaxHp && y > 27)
            gAgentHealing = TRUE;
        if (gAgentPokedex && gAgentHealing)
        {
            nextMap = MAP_VIRIDIAN_CITY_POKEMON_CENTER_1F;
            exitKey = DPAD_UP;
        }
        else if (gAgentPokedex && gAgentBubble)
        {
            targetX = 21; targetY = 0; exitKey = DPAD_UP;
        }
        else if (gAgentPokedex || gAgentParcel)
        {
            targetX = 24; targetY = 39; exitKey = DPAD_DOWN;
        }
        else
        {
            targetX = 36; targetY = 20; exitKey = DPAD_UP;
        }
        break;
    case MAP_VIRIDIAN_CITY_MART:
        targetX = 4; targetY = 7; exitKey = DPAD_DOWN;
        break;
    case MAP_PEWTER_CITY:
        if (gAgentWaterGun && gAgentHp < gAgentMaxHp)
            gAgentHealing = TRUE;
        if (gAgentHealing || (gAgentWaterGun && gAgentWaterPp <= 4))
        {
            nextMap = MAP_PEWTER_CITY_POKEMON_CENTER_1F; exitKey = DPAD_UP;
        }
        else if (gAgentWaterGun)
        {
            nextMap = MAP_PEWTER_CITY_GYM; exitKey = DPAD_UP;
        }
        else
        {
            targetX = 21; targetY = 39; exitKey = DPAD_DOWN;
        }
        break;
    case MAP_PEWTER_CITY_GYM:
        if (gAgentHealing)
        {
            nextMap = MAP_PEWTER_CITY; exitKey = DPAD_DOWN;
        }
        else
        {
            targetX = 6; targetY = 6; interact = TRUE;
        }
        break;
    case MAP_PEWTER_CITY_POKEMON_CENTER_1F:
    case MAP_VIRIDIAN_CITY_POKEMON_CENTER_1F:
        if (gAgentHp == gAgentMaxHp && GetMonData(&gPlayerParty[0], MON_DATA_PP1) > 4 &&
            !GetMonData(&gPlayerParty[0], MON_DATA_STATUS) && (!gAgentWaterGun || gAgentWaterPp > 4))
            gAgentHealing = FALSE;
        if (gAgentHealing)
        {
            targetX = 7; targetY = 4; interact = TRUE;
        }
        else
        {
            nextMap = map == MAP_PEWTER_CITY_POKEMON_CENTER_1F ? MAP_PEWTER_CITY : MAP_VIRIDIAN_CITY;
            exitKey = DPAD_DOWN;
        }
        break;
    case MAP_ROUTE2:
        if (gAgentTraining)
            AgentGrassTarget(x, y, &targetX, &targetY);
        else if (gAgentHealing && y > 30)
        {
            targetX = 9; targetY = 79; exitKey = DPAD_DOWN;
        }
        else if (y > 30)
        {
            nextMap = MAP_ROUTE2_VIRIDIAN_FOREST_SOUTH_ENTRANCE; exitKey = DPAD_UP;
        }
        else
        {
            targetX = 9; targetY = 0; exitKey = DPAD_UP;
        }
        break;
    case MAP_ROUTE2_VIRIDIAN_FOREST_SOUTH_ENTRANCE:
        nextMap = gAgentHealing ? MAP_ROUTE2 : MAP_VIRIDIAN_FOREST;
        exitKey = gAgentHealing ? DPAD_DOWN : DPAD_UP;
        break;
    case MAP_VIRIDIAN_FOREST:
        // Advance toward Pewter if its exit is nearer than the return to Viridian.
        if (gAgentHealing && y > 25)
        {
            nextMap = MAP_ROUTE2_VIRIDIAN_FOREST_SOUTH_ENTRANCE; exitKey = DPAD_DOWN;
        }
        else
        {
            nextMap = MAP_ROUTE2_VIRIDIAN_FOREST_NORTH_ENTRANCE; exitKey = DPAD_UP;
        }
        break;
    case MAP_ROUTE2_VIRIDIAN_FOREST_NORTH_ENTRANCE:
        nextMap = MAP_ROUTE2; exitKey = DPAD_UP;
        break;
    default:
        return 0;
    }
    if (nextMap >= 0 && !AgentWarpTarget(nextMap, x, y, exitKey, &targetX, &targetY))
        return 0;
    if (x == targetX && y == targetY)
    {
        if (interact)
        {
            if (GetPlayerFacingDirection() != DIR_NORTH)
                return DPAD_UP;
            gAgentConfirm = TRUE;
        }
        return exitKey;
    }
    if (map == MAP_VIRIDIAN_FOREST && lastMap == map &&
        plannedX == targetX && plannedY == targetY && sAgentPathLength &&
        (abs(x - lastX) + abs(y - lastY) == 1))
    {
        held = sAgentKeys[sAgentPath[--sAgentPathLength]];
        lastX = x;
        lastY = y;
    }
    else if (x != lastX || y != lastY || map != lastMap || !held ||
             plannedX != targetX || plannedY != targetY ||
             (map == MAP_VIRIDIAN_FOREST && (gMain.vblankCounter2 & 63) == 0 &&
              gPlayerAvatar.tileTransitionState == T_NOT_MOVING))
    {
        sAgentPathLength = 0;
        cells = gMapHeader.mapLayout->width * gMapHeader.mapLayout->height;
        if (cells > AGENT_MAX_CELLS)
            return 0;
        workspace = Alloc((map == MAP_VIRIDIAN_FOREST ? 6 : 5) * cells);
        if (workspace == NULL)
            return 0;
        distance = workspace;
        first = (u8 *)(distance + 2 * cells);
        risk = NULL;
        if (map == MAP_VIRIDIAN_FOREST)
        {
            risk = first + cells;
            AgentMarkTrainerSight(risk, gMapHeader.mapLayout->width, gMapHeader.mapLayout->height);
        }
        held = AgentFirstStep(x, y, targetX, targetY, distance, first, distance + cells, risk);
        Free(workspace);
        plannedX = targetX;
        plannedY = targetY;
        lastMap = map;
        lastX = x;
        lastY = y;
    }
    return held;
}

