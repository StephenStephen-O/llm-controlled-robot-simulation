# LLM-Controlled Robot Simulation

A four-legged robot that follows plain-English instructions in simulation. Claude looks through the robot's cameras, reads its distance sensor and decides each move. A separate controller turns every decision into walking.

![The robot crawls under a table and sits down next to a red ball, with Claude's reason for each move](media/demo.gif)

You type *"Find the red ball and sit down next to it."* There is no map, no route and no coordinates in the code. Move the furniture, and the same code finds another way.

**Built with** Python, the Claude API (tool use), OpenCV, NumPy and [Webots](https://cyberbotics.com), a free, open-source robot simulator. You don't need a real robot.

## How it works

![One real decision: the photo and distances Claude got, the move it chose, and the motor angles that followed](media/how-it-works.png)

The problem is split in two. A language model is good at deciding what to do next, but far too slow to keep a robot on its feet.

| | High level: Claude | Low level: `dog.py` and `gait.py` |
|---|---|---|
| **Decides** | Where to look, turn and walk, and in which posture | The angles of 12 motors |
| **How often** | About once every 3 seconds | About 62 times a second |
| **Works from** | Four cameras, distances and your instruction | Leg geometry, body tilt and the distance sensor |

1. **Look.** `dog_agent.py` sends Claude a photo and the distances ahead, for example: *"Room ahead 1.4 m, ahead-left 1.3 m, ahead-right 1.5 m."*
2. **Decide.** Claude answers with tool calls such as `walk(meters=2, style=crouch)`, each with a one-line reason that appears in the chat window.
3. **Move.** The controller works out every leg angle with inverse kinematics and trots. It stops by itself if something that won't fit is less than 0.5 m ahead.
4. **Repeat.** The result goes back to Claude: how far it really walked, what stopped it and how much room there is now.

The API call runs in the background, so the robot keeps its balance while Claude thinks.

## Results

![The path walked in each room, seen from above](media/two-rooms.png)

The same code and the same instruction, in two rooms:

| | Room A | Room B |
|---|---|---|
| Found the ball and sat down | Yes | Yes |
| Decisions | 54 | 28 |
| Time in the simulation | 188 s | 129 s |
| API cost | $0.27 | $0.13 |

Every run is different. In a later run of room B, the robot got caught under the table. Claude checked the rear camera (*"Checking whether the table is snagging my rear."*), crouched (*"Staying low in case the tabletop is catching me."*), got free and still reached the ball, in 45 decisions.

**Limits:** these are single runs, not a benchmark. The robot sometimes brushes against boxes in tight spaces, and it has only been tested in simulation.

## Run it on your computer

### 1. Get Webots
Download it free from **[cyberbotics.com](https://cyberbotics.com)** (Windows, macOS or Linux) and install it. This project was built with version R2027a.

### 2. Get this project
Click the green **Code** button at the top of this page, choose **Download ZIP**, and unzip it.

### 3. Install the Python packages
You need Python 3.10 or newer. Open a terminal in the project folder and run:

```bash
python3 -m pip install -r requirements.txt
```

On Windows, type `python` instead of `python3`.

### 4. Connect it to Claude
Claude's decisions come from the Claude API, which is paid. A run costs roughly $0.10 to $0.30. Pick one way:

- **Sign in, with no key to look after.** Install Anthropic's [`ant` tool](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart) and run `ant auth login`.
- **Use an API key.** Create one in the [Claude Console](https://platform.claude.com), then make your own settings file:

  ```bash
  cp .env.example .env
  ```

  Open `.env` in a text editor and paste your key after the `=`. Never share that file. Git is already set to ignore it.

### 5. Tell Webots which Python to use
Run this to see where your Python is:

```bash
python3 -c "import sys; print(sys.executable)"
```

In Webots, open **Preferences** (in the **Webots** menu on a Mac, in the **Tools** menu on Windows and Linux). On the **General** tab, paste that path into **Python command**.

### 6. Open a room and press play
Choose **File > Open World** and pick `worlds/maze_A.wbt`. The first time, Webots downloads the robot and the boxes, so you need to be online.

Your browser opens a chat window. Type:

> Find the red ball and sit down next to it.

When it has finished, try *"Show me a trick."* Then open `worlds/maze_B.wbt`, where the furniture has moved.

## The files

| File | What it does |
|---|---|
| `controllers/dog_agent/dog_agent.py` | Connects Claude to the robot: the prompt, the tools and the decision loop |
| `controllers/dog_agent/dog.py` | Turns, walks, crouches and sits, and reads the distance sensor |
| `controllers/dog_agent/gait.py` | The trot: inverse kinematics for four legs |
| `controllers/dog_agent/chat.py` | The chat window |
| `worlds/maze_A.wbt`, `worlds/maze_B.wbt` | The two rooms |
| `protos/RobotDog.proto` | The robot, with a wide camera and a distance sensor added |

## Things to try

- Pause the simulation, click a box or the table and drag it to a new place, then give the same instruction.
- Give it a different goal: *"Walk to the wooden crate and lie down"* or *"Look around and tell me what you see."*
- Change `'medium'` to `'low'` or `'high'` in `dog_agent.py` and compare the number of decisions.
- Add a move of your own: describe it in `TOOLS`, then handle it in `move()`.

## If something doesn't work

- **The console says `No module named 'anthropic'` or `'cv2'`:** Webots is using a different Python from the one with your packages. Repeat step 5.
- **The chat says there's no sign-in or API key:** repeat step 4, then reload the world.
- **The chat window doesn't open:** go to `http://localhost:8765` while the simulation is running.
- **The room opens without the robot or the boxes:** check your internet connection and open the world again.
- **The robot gets stuck:** tell it what you see, for example *"You're caught on a table leg."* Or reload the world and try again.

## Credits and license

The code is free to use under the [MIT license](LICENSE).

The four-legged robot model is by Greg McKechnie, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0), and comes with Webots. This project adds a camera and a distance sensor to it. The paw-waving pose comes from Webots' own demo for that robot. The boxes and backgrounds also belong to Webots' library. None of these models are stored here: Webots downloads them when you open a room.
