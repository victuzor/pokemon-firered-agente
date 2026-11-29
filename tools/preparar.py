"""Aplica a integração da demonstração em uma cópia da revisão fixada do FireRed."""
from pathlib import Path
import shutil
import sys

source = Path(sys.argv[1]) / "src"
agent = Path(__file__).resolve().parents[1] / "agente" / "navegacao.inc"


def replace_once(path, old, new):
    content = path.read_text(encoding="utf-8")
    if new in content:
        return
    if content.count(old) != 1:
        raise SystemExit(f"Revisão incompatível em {path}: {old!r}")
    path.write_text(content.replace(old, new), encoding="utf-8")


shutil.copyfile(agent, source / "navegacao.inc")
replace_once(source / "overworld.c", "void CB1_Overworld(void)\n{",
             '#include "pokemon.h"\n#include "item.h"\n#include "constants/items.h"\n#include "constants/moves.h"\n#include "constants/event_object_movement.h"\n#include "constants/flags.h"\n#include "constants/vars.h"\n'
             '#include "navegacao.inc"\n\nvoid CB1_Overworld(void)\n{')
replace_once(source / "overworld.c", "DoCB1_Overworld(gMain.newKeys, gMain.heldKeys);",
             "DoCB1_Overworld(gMain.newKeys, gMain.heldKeys | AgentFieldKeys());")

# This boot path belongs only to the demonstration build. No save file is needed.
replace_once(source / "main.c", "static void InitMainCallbacks(void)\n{", """
static void StartAgentDemo(void)
{
    SetSaveBlocksPointers();
    Sav2_ClearSetDefault();
    gSaveBlock2Ptr->playerName[0] = EOS;
    gSaveBlock1Ptr->rivalName[0] = EOS;
    SetMainCallback2(CB2_NewGame);
}

static void InitMainCallbacks(void)
{""".lstrip())
replace_once(source / "main.c", "SetMainCallback2(CB2_InitCopyrightScreenAfterBootup);",
             "SetMainCallback2(StartAgentDemo);")
replace_once(source / "main.c", '#include "overworld.h"',
             '#include "overworld.h"\n#include "new_game.h"\n#include "pokemon.h"\n#include "battle.h"\n'
             'extern u8 gAgentConfirm;\nextern u16 gAgentStarterSpecies;\nextern u8 gAgentStarterLevel;\nextern u8 gAgentBattleOutcome;')
replace_once(source / "main.c", "u16 keyInput = REG_KEYINPUT ^ KEYS_MASK;",
             """u16 keyInput = REG_KEYINPUT ^ KEYS_MASK;
    if (gPlayerPartyCount)
    {
        gAgentStarterSpecies = GetMonData(&gPlayerParty[0], MON_DATA_SPECIES);
        gAgentStarterLevel = GetMonData(&gPlayerParty[0], MON_DATA_LEVEL);
    }
    if (gMain.inBattle && gBattleOutcome)
        gAgentBattleOutcome = gBattleOutcome;
    if ((gMain.inBattle || gAgentConfirm) && (gMain.vblankCounter2 & 15) == 0)
        keyInput |= (!gMain.inBattle && gAgentConfirm == 2) ? B_BUTTON : A_BUTTON;""")

controller = source / "battle_controller_player.c"
replace_once(controller, "static void HandleInputChooseAction(void)\n{",
             "extern u8 gAgentTraining;\n\nstatic void HandleInputChooseAction(void)\n{")
replace_once(controller, "        switch (gActionSelectionCursor[gActiveBattler])",
             """        // Preserve HP and PP on Route 1. The rival battle uses Fight.
        gActionSelectionCursor[gActiveBattler] = ((gBattleTypeFlags & BATTLE_TYPE_TRAINER) || gAgentTraining) ? 0 : 3;
        switch (gActionSelectionCursor[gActiveBattler])""")
replace_once(controller, '#include "battle.h"',
             '#include "battle.h"\n#include "battle_main.h"\n#include "constants/opponents.h"')
replace_once(controller, "void HandleInputChooseMove(void)\n{",
             """extern u16 gAgentBattleMove;
extern u8 gAgentReachedPewter;
extern u16 gAgentBrockTurn;
extern u16 gAgentBrockTarget;
extern u32 gAgentBrockScore;

static u32 AgentMoveUtility(u16 move, u8 attacker, u8 target)
{
    u8 moveType = gBattleMoves[move].type;
    u8 accuracy = gBattleMoves[move].accuracy;
    u8 type1 = gBattleMons[target].type1;
    u8 type2 = gBattleMons[target].type2;
    u32 score = gBattleMoves[move].power * (accuracy ? accuracy : 100);
    int i;
    score *= IS_BATTLER_OF_TYPE(attacker, moveType) ? 15 : 10;
    for (i = 0; TYPE_EFFECT_ATK_TYPE(i) != TYPE_ENDTABLE; i += 3)
    {
        if (TYPE_EFFECT_ATK_TYPE(i) == moveType &&
            (TYPE_EFFECT_DEF_TYPE(i) == type1 || TYPE_EFFECT_DEF_TYPE(i) == type2))
            score = score * TYPE_EFFECT_MULTIPLIER(i) / TYPE_MUL_NORMAL;
    }
    return score;
}

void HandleInputChooseMove(void)
{""")
replace_once(controller, "    PreviewDeterminativeMoveTargets();\n    if (JOY_NEW(A_BUTTON))",
             """    if (JOY_NEW(A_BUTTON))
    {
        u8 slot;
        u8 target = GetBattlerAtPosition(B_POSITION_OPPONENT_LEFT);
        u32 bestScore = 0;
        for (slot = 0; slot < MAX_MON_MOVES; ++slot)
        {
            u16 move = moveInfo->moves[slot];
            u32 score;
            if (move == MOVE_NONE || !moveInfo->currentPp[slot])
                continue;
            score = gAgentReachedPewter ? AgentMoveUtility(move, gActiveBattler, target) : gBattleMoves[move].power;
            if (score > bestScore)
            {
                bestScore = score;
                gMoveSelectionCursor[gActiveBattler] = slot;
                gAgentBattleMove = move;
            }
        }
        if ((gBattleTypeFlags & BATTLE_TYPE_TRAINER) && gTrainerBattleOpponent_A == TRAINER_LEADER_BROCK)
        {
            gAgentBrockTarget = gBattleMons[target].species;
            gAgentBrockScore = bestScore;
            ++gAgentBrockTurn;
        }
    }
    PreviewDeterminativeMoveTargets();
    if (JOY_NEW(A_BUTTON))""")
