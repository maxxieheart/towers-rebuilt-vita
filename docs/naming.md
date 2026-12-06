# Renamed fields and functions

Many fields and functions were first named after their offset or address in the original
(`f304` = the field at +0x304, `rain_set_4b890` = the function at 0x4b890), because their
meaning was not known yet. Once it became clear, they were renamed. This list maps the old
names to the new ones, so that older notes in `RECON.md` and `docs/` still make sense.
The address comments (`/* 0x4b890 */`, `+0x304`) stay in the code next to the new names.

Names that are still offsets are fields whose meaning is not certain yet. Their comments say
what is known.

## `Obj` (src/game/world/object.h)

| Old | New | Offset (PS2 / Xbox) | Why |
|---|---|---|---|
| `f304` | `arrow_count` | +0x308 / +0x304 | The HUD shows it as the arrows left; `SetProjectiles` caps it (`max_arrows`); survival mode refills it. |
| `f334` | `melee_range0` | +0x334 / +0x330 | Set from the enemy record's `melee_range[0]` (actor_create.c). |
| `range_330` | `attacker_range` | +0x330 / +0x32c | Set from the enemy record's `attacker_range`. |
| `range_338` | `melee_range1` | +0x338 / +0x334 | Set from `melee_range[1]`. |
| `range_33c` | `melee_range2` | +0x33c / +0x338 | Set from `melee_range[2]`. |
| `f464` | `script_controlled` | +0x464 | Set while a cinematic holds the character (0x86a30 / 0x86a90, bard_game.c). |
| `f4ee` | `blast_launched` | +0x4ee | Set when an explosion throws the character (StruckByExplosion, 0x834b0); cleared by Ressurect. |
| `f4f0` | `burn_started` | +0x4f0 | Set when gradual burning begins (gradual_burn.c). |
| `f4f8` | `burn_lit` | +0x4f8 | How many of the burning bones are lit so far. |
| `f500` | `on_hud_meter` | +0x500 | Set by `IncHelmsDeepHUD`, cleared by `DecHelmsDeepHUD` / `ObjectDie`: counted on Helm's Deep's meter. |
| `timer528` | `fall_timer` | +0x528 | `Fall(name, t)`: when it runs out the character falls (flags +0x49c bit 6). |
| `timer52c` | `stand_up_timer` | +0x52c | `StandUp(name, t)`: when it runs out the character stands up again. |

Kept as offsets for now (meaning not certain): `f3b0`, `f440`, `f465`, `f466`, `f498`,
`struck_i40`, `struck_b44`, and the flag bytes and words `flags100`-`flags102`, `flags110`,
`flags114` and `flags49c`, whose bits are described where they are used.

## `GameCamera` (src/game/camera/camera.h)

| Old | New | Offset (Xbox) | Why |
|---|---|---|---|
| `b18a` | `allow_hero_cam` | +0x18a | Set by the script command `AllowHeroCam` (cameraobj.c); on after `initialize`. |
| `b18c` | `allow_arrow_cam` | +0x18c | Set by `AllowArrowCam`; off after `initialize`. |

Kept as offsets: `b188` (its role in the solve is described in the header), `q314`, `q31c`
(only cleared), `dbg8d`, `dbg8e`.

## Looked at, nothing renamed

- `src/game/world/actor.h`: no offset names left.
- `src/game/world/service.h`: `f18`, `u1c`, `o20` of the Helm's Deep damage service are stored
  but never read by the game, so there is nothing to name them after.
- `src/game/player/player.h`: `f0e8`-`f0f8`, `f104`, `f111`, `f1d4` are only cleared by
  `initialize`; their use is not known yet.

## `PfxCamera` (src/game/fx/pfx.h)

| Old | New | Offset (Xbox ClCamera) | Why |
|---|---|---|---|
| `m670` | `view` | +0x670 | The view matrix: billboards take their depth from it, and the port builds it from the eye and its right / up / forward axes (pfxdraw_gl.c). |

Kept: `m430` (which matrix the Xbox keeps there is not confirmed), `unk90` (only zeroed), and
the `c60`..`c70` names in comments, which are the Xbox's vertex shader constant registers.

## Also looked at, nothing renamed

- `src/game/hud/hud.h`: `fbc`, `fc0` of `HudControl` are never read; `pad25` is padding.
- `src/game/frontend/frontend.h`: `f21c` (only cleared), `f224` (set to 1.0 when the character
  select opens; its use is not known), `f598` (only cleared).

## `RainData` (src/game/world/weather.h) and its functions

Checked against the PS2 executable's named `ClRain` setters, which write the same words of
`ClRain::smData` (PS2 0x55d640, Xbox 0x40f830).

| Old | New | Xbox | Why |
|---|---|---|---|
| `f838` | `drop_interval` | 0x40f838 | `setDropsPerSecond(n)` stores 1 / (n x 1666.67): the seconds between drops. |
| `f83c` | `drop_speed` | 0x40f83c | `setDropVelocity`; `getDefaultDropVelocity` is 30, the rain's value. |
| `f840` | `drop_alpha_top` | 0x40f840 | `setDropAlphaRange`'s first argument; `wSetRainDropAlphaFactor` passes the default top alpha there. |
| `f844` | `drop_alpha_bottom` | 0x40f844 | Its second argument, the default bottom alpha. |
| `f888` | `spawn_radius` | 0x40f888 | `setSpawnRadius`; `getDefaultDropSpawnRadius` is 60, the rain's value. |
| `rain_set_4b890` | `rain_set_drop_alpha_range` | 0x4b890 | It is `setDropAlphaRange`. |

Kept: `f858`, `f85c`-`f864` and `rain_set_4b910` (the Xbox's own setter for them has no PS2
counterpart with a name), `f878`, `f87c`, `f88c`, `f8ac`, `f8b0`, `f8e0`, and the wind's
`f9dc`-`f9e4`.

## More fields (checked in the PS2 executable's decompiled code)

| Old | New | Where | Why |
|---|---|---|---|
| `Obj.f465` | `is_flocker` | +0x465 | Only `CAnimObj::setIsFlocker` writes it. |
| `Obj.f466` | `weapon_on` | +0x466 | A data trigger of kind 4 in the animation sets / clears it, `SetNextAnim` clears it, and Weapon2World only tests the weapon while it is set. |
| `Brain.b242` | `targets_player` | +0x242 | `ClTargetDetector::PickTargets` sets it to "the target is the player". |
| `ProjectileObj.f538` | `blocked` | Xbox +0x538 (PS2 +0x548) | `ClProjectileObj::block` sets it when the projectile glances off a blocking character. |

Looked at and kept: `Obj.f440` (stores the collision message's +0x14 word, which every ported
sender sets to 0), `f3b0` and `f498` (only set or cleared, never read), `Brain.f11c`, `b120`,
`b247`, `ProjectileObj.f53a` and `f5b0` (their comments now say what they do).

## Numbers that became names

- **Messages** (`MSG_*`, `world/object.h`): numbers 0x00-0x18 are the script events (the
  `event_names` table in `world/scriptobj.c`), the higher ones are named after the PS2's
  `MessageManager` function that sends them or what every handler does with them. Numbers
  without a certain meaning (0x19-0x1b, 0x1d-0x1f, 0x21, 0x24, 0x26, 0x27, 0x2a, 0x2c, 0x2f,
  0x32, 0x35, 0x37 and up) are still numbers.
- **What an object is** (`OBJ_IS_*`, `flags114`): the PS2's `CEngineObj::isA(kind)` tests bit
  `kind` of +0x114; each name follows the constructor that sets the bit.
- **Animation and brain inputs** (`INP_*`, `world/inputs.h`): the game's own names from the PS2
  executable (`gAnimInputNames`, `gBrainInputNames`).
- **Character flags** (`ACTOR_BLOCKING`, `ACTOR_ON_GROUND`, `ACTOR_ON_SCREEN`, `flags49c`): the
  three bits whose meaning is certain; the others are still numbers.

## Files

`world/actor_bindings.c` (3,467 lines) was split by topic, without changing any code:
`actor_bindings.c` (general commands, shared helpers, the install table),
`actor_bindings_combat.c`, `actor_bindings_brain.c`, `actor_bindings_anim.c` and
`actor_bindings_bosses.c`. The helpers they share are declared in
`actor_bindings_internal.h`.

## Round 3 (checked in the PS2 decompile)

**Rain and wind** (`RainData`, `WindData`; PS2 `ClRain::smData` 0x55d640 / `ClWind::smData` 0x55e320, the
same layout as the Xbox's):

| Old | New | Xbox | Why |
|---|---|---|---|
| `f858` | `splash_interval` | 0x40f858 | `ClRain::tick` spawns a splash each time this many seconds pass. |
| `f85c`, `f860` | `splash_alpha_start`, `splash_alpha_end` | 0x40f85c / 0x40f860 | Set together (0x4b910, clamped 0..1); `drawSplashes` takes the start and the step. |
| `f864` | `splash_alpha_step` | 0x40f864 | (end - start) / 0.5: the change a second over a splash's half second. |
| `rain_set_4b910` | `rain_set_splash_alpha_range` | 0x4b910 | Sets the three above. |
| `f878` | `flake_interval` | 0x40f878 | `ClRain::tick` spawns a snowflake each time this many seconds pass. |
| `f88c` | `wind_scale` | 0x40f88c | `drawDrops` / `drawSnowDrops` multiply the wind vector by it. |
| `f8ac`, `f8b0` | `spawn_center_on`, `spawn_center` | 0x40f8ac / 0x40f8b0 | `ClRain::setSpawnCenter(on, point)` writes them; `tick` uses the point while on. |
| `f8e0` | `last_camera_pos` | 0x40f8e0 | `tick` measures the camera's move from it and stores the new place. |
| `f9e0` | `lens_drop_rate` | 0x40f9e0 | `ClWind::tick`: 60 x the gust, falling 20 a second, passed to `ClLenseWater::setRate`. |
| `f9e4` | `gust_rain` | 0x40f9e4 | `ClWind::tick` sets it when a gust over 0.6 turns the rain heavy. |

Kept: `f87c` (snow 10, packed beside the wind's strength in `spawnSnowflake`) and `f9dc` (0.6,
`setRate`'s second value): their meaning is not shown.

**Brain**: `b247` -> `no_path_count` (+0x247): counts `MSG_NO_PATH`, cleared by `FinalizeTarget`.

**Messages**: 0x1b `MSG_BEHIND_TARGET` (RangeService, when the body stands behind its target; the brain
answers `INP_OPP_ATTACK`), 0x1d `MSG_SHOT_AT` (sent to whoever is fired at; the brain answers
`INP_SHOTAT`), 0x26 `MSG_NO_PATH` (BrainGotoService found no path), 0x2f `MSG_DETACHED`, 0x32
`MSG_KNOCK_BACK` (the script's KnockBack), 0x35 `MSG_END_DAMAGING` (the script's EndDamaging).

**Written but never read** in the PS2 code (so the original does nothing with them): `Obj.f3b0`
(cleared by ClGameObj's constructor and Ressurect), `f440` (set from `MSG_COLLIDED`), `f498`
(cleared by CActor's constructor, Init and CBrain::StopFollowingLeader). Their names stay.

**Not decided**: the player's `f0e8`-`f0f8`, `f104`, `f111`, `f1d4`. The Xbox and PS2 compilers
store ClPlayer's values in different orders, and several unnamed PS2 values have the same size,
so no pairing is certain.

## Round 4 (the recompiled Xbox code, searched for each address)

Searching the lifted Xbox code (`recomp/`, built from the user's `Default.xbe`) for the functions that
read or write a fixed address settles what the PS2 decompile could not:

- **The player's `f0e8`-`f0f8`** were `ClPlayer::smForceWeaponObbTestList` (PS2: 20 bytes), a list of
  five objects: `ForcePlayerWeaponObbTestOn` / `Off` (0xafe10 / 0xafea0) add and remove, Weapon2World
  (0xbe0d0) and `checkLaunchedCollision` (0xdad20) read them. The port keeps that list as
  `player_force_obb[5]`; the five fields were a second, unused copy and are gone. `player_initialize`
  now clears `player_force_obb` as the original's initialize (0x97b10) does.
- **The player's `f1d4`** was the low byte of `player_attack_trigger` (0x43b1d4): gone.
- **The player's `f104` and `f111`**: written by initialize only, read by nothing in the Xbox or the
  PS2 code. They keep their names.
- **Message 0x24** -> `MSG_FOLLOW_LOST`: BrainFollowService (0xb6330) sends it when the leader is
  farther than the body's `lose_dist`; the brain answers `INP_LEADER_TOO_FAR_COMBAT`. **Message
  0x1a**: the brain handles it, but no Xbox code sends it with a fixed number.
- **Rain `f87c`**: written by ClRain::initialize only on the Xbox (the PS2's spawnSnowflake reads it).
  **Wind `f9dc`**: read only by ClWind::tick (0x4d9f0), for the lens drops.

## Round 5 (fields inside objects: where the lifted Xbox functions use each offset)

`PathObj.f380` -> `play_dist` (+0x380, 200): ClSoundPathObj's Update (0xc5570) starts the sound within
`play_dist` + 5 of the path and stops it beyond `play_dist` + 20.

Set but never read in the Xbox code (so the original does nothing with them; names kept, comments say so):
`PathObj.f384` (the "+20" is a fixed number in Update), the level select's `f21c` and `f224`, the camera's
`q314`, `q31c`, `dbg8d`, `dbg8e`, the projectile's `f4b0`, the figure's `f5f0`, the HUD control's `fbc` /
`fc0` (touched by none of the HUD functions). The projectile's `f53a` is read, but the Xbox and the PS2
code only ever set it to 0, so the tests on it never pass in the original either.

Still open: the shop's `f598`, a row index into the table at 0x19d4b4 counted up by 0x6e5b0, which the
port does not need yet.

## Round 6

| Old | New | Where | Why |
|---|---|---|---|
| `AnimState.f0c` | `speed` | +0x0c | The animation starts at this speed, times the character's random speed (animstate.c). |
| `AnimState.f10` | `max_time` | +0x10 | After this long in the state the controller sends `INP_EXPIRED` (0 = no limit). |
| `BrainState.f4` | `min_time` | +0x04 | After this long the brain controller sets input bit 3, `INP_BRAIN_MIN`. |
| `BrainState.f8` | `max_time` | +0x08 | The state's time limit is drawn from `max_time - max_time_range` .. `max_time`. |
| `BrainState.f0c` | `max_time_range` | +0x0c | `AddBrainState`'s third number minus its second. |
| `PlayerStats.f70` | `max_experience` | +0x70 | Saved as the game's "max experience" (save offset 0x44); set with the experience when a hero starts. |
| `Boulder.f5c` | `start_axis` | +0x5c | Copied into `axis` by the constructor, as `start_pos` / `pos` and the other start / now pairs. |

`KillMeter.f1c`, `f30`, `f44`, `f58`: each is the fifth slot after a list of four (kill levels, tax,
decay and get-hit rates); the game fills only four.

## Round 7

- The shop's `f598` -> `demo_step` (+0x598): which of the combo's animations (table 0x19d4b4: up to seven
  animation numbers and the combo's number a row) the shop's hero is playing. The shop clears it
  (0x6f670 / 0x6fca0); the drawing (0x6e5b0) counts it up. The port's drawing (`fe_gl.c`) keeps its own
  count, as its comment said.
- The blow message's +0x40 / +0x44 (`Msg.i40`, `b44`) and where a character keeps them (`struck_i40`
  +0x4ac, `struck_b44` +0x4ef): written by Init and Struck, read nowhere in the Xbox code (the other
  reads of +0x4ac belong to siege ladders and projectiles). Names kept, comments say so.
- Not settled: the brain's `f11c` / `b120` (their Xbox offsets are shared with every object's `type`,
  so the search cannot tell them apart), the camera's `i0c`, the pickup record's `i20`.

## Round 8

- The brain's `f11c` (+0x11c): the PS2's CBrain constructor sets it to 15 (`param[0x47]`), the player's
  `initAfterLoad` to 0; nothing in the PS2 code reads it. `b120` (+0x120): 1 for the heroes; nothing in
  the PS2 brain code reads it (the +0x120 uses there are the character's MotionManager).
- The camera's `i0c` (+0x0c): no ported camera function uses it; in the Xbox code +0x0c is mostly the
  fourth word of copied vectors, so the search cannot single it out.

What is still unnamed after eight rounds: these three, the pickup record's `i20`, the figure's `f28`,
the pose's `f00`, message 0x1a, and the weather's `f87c` / `f9dc`. None of them is read by any ported
code; naming them would take watching the original while it runs, or porting more of it.
