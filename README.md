<h1 align="center"><code>hllrcon</code> - Hell Let Loose RCON</h1>

<p align="center">
<a href="https://github.com/timraay/hllrcon/releases" target="_blank">
    <img src="https://img.shields.io/github/release/timraay/hllrcon.svg" alt="Release">
</a>
<a href="https://pypi.python.org/pypi/hllrcon" target="_blank">
    <img src="https://img.shields.io/pypi/v/hllrcon.svg" alt=PyPI>
</a>
<a href="https://codecov.io/gh/timraay/hllrcon" target="_blank">
    <img src="https://codecov.io/gh/timraay/hllrcon/graph/badge.svg?token=E60H3U7RQA" alt="Branch Coverage">
</a>
<a href="https://github.com/timraay/hllrcon/blob/main/LICENSE" target="_blank">
    <img src="https://img.shields.io/github/license/timraay/hllrcon.svg" alt="License">
</a>
<a href="https://github.com/timraay/hllrcon/graphs/contributors" target="_blank">
    <img src="https://img.shields.io/github/contributors/timraay/hllrcon.svg" alt="GitHub contributors">
</a>
<a href="https://github.com/timraay/hllrcon/issues" target="_blank">
    <img src="https://img.shields.io/github/issues/timraay/hllrcon.svg" alt="GitHub issues">
</a>
<a href="https://github.com/timraay/hllrcon/pulls" target="_blank">
    <img src="https://img.shields.io/github/issues-pr/timraay/hllrcon.svg" alt="GitHub pull requests">
</a>
<a href="https://github.com/timraay/hllrcon/stargazers" target="_blank">
    <img src="https://img.shields.io/github/stars/timraay/hllrcon.svg" alt="GitHub stars">
</a>
</p>

---

**hllrcon** is an asynchronous Python implementation of the [Hell Let Loose](https://www.hellletloose.com/game/hll) and [Hell Let Loose: Vietnam](https://www.hellletloose.com/game/hll-vietnam) RCON protocol.  
It allows you to interact with your HLL and HLL:V servers programmatically, supporting modern Python async features and robust error handling.

## Features

- Full async/await support
- Command execution and response parsing
- Collection of vanilla maps, factions, weapons, and more
- Alternative interfaces for synchronous applications
- Compatible with both _Hell Let Loose_ and _Hell Let Loose: Vietnam_
- Well-typed and tested

## Installation

```sh
pip install hllrcon
```

## Usage
```py
import asyncio
from hllrcon import HLLRcon, HLLLayer


async def main():
    # Initialize client
    rcon = HLLRcon(
        host="127.0.0.1",
        port=12345,
        password="your_rcon_password",
    )

    # Send commands. The client will (re)connect for you.
    await rcon.broadcast("Hello, HLL!")
    await rcon.change_map(HLLLayer.STALINGRAD_WARFARE_DAY)
    players = await rcon.get_players()

    # Close the connection
    rcon.disconnect()


    # Alternatively, use the context manager interface to avoid
    # having to manually disconnect.
    async with rcon.connection():
        assert rcon.is_connected() is True
        await rcon.broadcast("Hello, HLL!")


if __name__ == "__main__":
    # Run the program
    asyncio.run(main())
```

Above example connects to servers running the original _Hell Let Loose_. Use `HLLVRcon` to connect to a _Hell Let Loose: Vietnam_ server instead.

```py
import asyncio
from hllrcon import HLLVRcon, HLLVLayer


async def main():
    # Initialize client
    rcon = HLLVRcon(
        host="127.0.0.1",
        port=12345,
        password="your_rcon_password",
    )

    # Connect and change the map
    async with rcon.connection():
        await rcon.change_map(HLLVLayer.WDEVA_WARFARE_DAY)

if __name__ == "__main__":
    asyncio.run(main())
```


For integration of synchronous applications, the `HLLSyncRcon` and `HLLVSyncRcon` classes are provided.

```py
from hllrcon.sync import HLLSyncRcon

rcon = HLLSyncRcon(
    host="127.0.0.1",
    port=12345,
    password="your_rcon_password",
)

# Connect and send a broadcast message
with rcon.connection():
    rcon.broadcast("Hello, HLL!")
```

The library contains a swathe of details about in-game maps, factions, weapons, vehicles, and more. Below is just an example of what it might be used for.

```py
from hllrcon import HLLWeapon

# Find a weapon by its ID
weapon_id = "COAXIAL M1919 [Stuart M5A1]"
weapon = HLLWeapon.by_id(weapon_id)

# Print out whichever vehicle seat the attacker must have been in, if any
if weapon.vehicle:
    for seat in weapon.vehicle.seats:
        if weapon in seat.weapons:
            print("This weapon belongs to the", seat.type.name, "seat")
            break
```
```py
from hllrcon import HLLLayer, HLLRcon, HLLTeam

# Get the AA Network capture zone (SMDM, 3rd sector, 2nd objective)
sector = HLLLayer.STMARIEDUMONT_WARFARE_DAY.sectors[2]
objective = sector.objectives[1]
assert objective.name == "AA Network"

# Get the current online players
rcon = HLLRcon(...)
players = await rcon.get_players()

# Calculate each team's capture strength towards the sector
strength = {HLLTeam.ALLIES: 0, HLLTeam.AXIS: 0}
for player in players.players:
    if player.faction is None:
        continue

    if player.world_position == (0.0, 0.0, 0.0):
        # Player is dead. Note: Does not exclude players bleeding out
        continue

    # Grant 3 strength if inside the strongpoint
    if objective.hard_capture_zone.is_inside(player.world_position):
        strength[player.faction.team] += 3

    # Only grant 1 strength if inside the capture zone
    elif objective.soft_capture_zone.is_inside(player.world_position):
        strength[player.faction.team] += 1

# Print out the results
print("Allied cap weight:", strength[HLLTeam.ALLIES])
print("Axis cap weight:", strength[HLLTeam.AXIS])
```

# Versioning

The Hell Let Loose franchise is constantly evolving, and game updates might alter its games' RCON interfaces in ways that are not backward-compatible.
This affects any tools and libraries that depend on it, including this library and any software utilizing it.

Releases of `hllrcon` only guarantee compatibility with the latest version of _Hell Let Loose_ and _Hell Let Loose: Vietnam_ at the time of release. See the release notes of a given version for more
information on what version this is.

This project uses its own versioning system similar to [Pragmatic Versioning principles](https://pragver.github.io/spec/) (i.e. `GRADE`.`MAJOR`.`MINOR`.`PATCH`).
However, there are differences in the way each of the four components are defined and what they guarantee:

- **`GRADE`** - Reserved for structural changes. Likely to increase only with the release of _Hell Let Loose: Vietnam_.
- **`MAJOR`** - Incremented when backward-incompatible changes are released.
- **`MINOR`** - Incremented when support for the previously supported game version is dropped.
- **`PATCH`** - Incremented when backward-compatible changes are released.

When specifying `hllrcon` as a dependency, it is recommended to pin the `MINOR` version but not the `PATCH` version. `MINOR` versions are still backward-incompatible
in that they require the game server to be updated. `MINOR` versions may be released before the game update it depends on.

# License

This project is licensed under the MIT License. See [`LICENSE`](/LICENSE) for details.
