"""LLM-controlled robot simulation: a four-legged robot that follows plain-English instructions.

You type an objective in the chat window. Claude looks through the robot's four cameras, reads its distance
sensor and decides the next move. A separate low-level controller (dog.py and gait.py) turns each move into
walking, and stops the robot before it walks into anything.

Nothing in this file knows what the room looks like: move the furniture, run it again, and the same code
has to cope.
"""
import os
import threading
from pathlib import Path

import anthropic
from controller import Robot

import chat
from dog import Dog

MODEL = 'claude-opus-5-6'
MAX_MOVES = 60                                     # per instruction, so a lost robot can't run up a bill

# What Claude is told before the first instruction.
SYSTEM = """You are Claude, and right now you have a body: a yellow four-legged robot dog \
(about 1.1 m long, 0.5 m wide and 0.7 m tall when standing) in a simulated room. You have \
cameras on every side, so you can look front, left, right or back without turning.

A person talks to you through a chat window. Do what they ask, one instruction at a time.

Your moves:
- look(view): see through one camera: front, left, right or back.
- turn(degrees): turn on the spot. Positive = left, negative = right.
- walk(meters, style): trot forward up to 2 m. style "normal"; "crouch" keeps your body \
low (about 0.55 m tall) so you can fit under things like a table; "high_step" lifts your \
feet high to step over low things up to about 10 cm tall, like a pole on the floor. A \
low-level controller does the walking and stops you if something that wouldn't fit \
your posture is less than 0.5 m ahead.
- jump(): jump straight up.
- sit(), lie_down(), give_paw(): tricks.
- done(note): call this when you've finished the person's instruction.

After every move you get your depth readings: room ahead (within your width), ahead-left \
and ahead-right, and whether there's something low to step over or something to duck \
under. You're 0.5 m wide, so a gap needs to be at least 0.8 m. If you're blocked twice in \
the same spot, go around another way. Look before you move and after moving.
Every move takes a `note`: one short sentence (at most 12 words) saying what you're doing \
and why. The person sees it in the chat. When you call done, also reply with one short \
sentence for the person."""

NOTE = {'type': 'string', 'description': 'One short sentence (max 12 words): what and why.'}


def tool(name, description, **inputs):
    inputs['note'] = NOTE
    return {'name': name, 'description': description, 'strict': True,
            'input_schema': {'type': 'object', 'properties': inputs, 'required': list(inputs),
                             'additionalProperties': False}}


# The moves Claude can choose from. To add one, describe it here and handle it in move() below.
TOOLS = [
    tool('look', 'See through one of your cameras.',
         view={'type': 'string', 'enum': ['front', 'left', 'right', 'back']}),
    tool('turn', 'Turn on the spot. degrees: -180 to 180, positive = left.',
         degrees={'type': 'number'}),
    tool('walk', 'Trot forward 0.2 to 2.0 m in a posture: normal, crouch (fit under things) or high_step (step over low things).',
         meters={'type': 'number'}, style={'type': 'string', 'enum': ['normal', 'crouch', 'high_step']}),
    tool('jump', 'Jump straight up.'),
    tool('sit', 'Sit down.'),
    tool('lie_down', 'Lie down.'),
    tool('give_paw', 'Sit and wave a front paw.'),
    tool('done', "Call when you've finished the person's instruction."),
]


# ---------------- what Claude gets back after each move ----------------
def readings(dog):
    """The distance sensor in words: how much room there is, and anything to step over or duck under."""
    c = dog.clearance()
    far = lambda v: 'clear for 6 m' if v >= 5.9 else f'{v:.1f} m'
    text = f"Room ahead {far(c['ahead'])}, ahead-left {far(c['left'])}, ahead-right {far(c['right'])}."
    if c['low_obstacle'] is not None:
        text += f" Something low to step over {c['low_obstacle']:.1f} m ahead."
    if c['overhead'] is not None:
        text += f" Something to duck under {c['overhead']:.1f} m ahead."
    return text + f' Posture: {dog.style}.'


TRICKS = {'jump': 'Jumped.', 'sit': 'Sitting.', 'lie_down': 'Lying down.', 'give_paw': 'Waved a paw, now sitting.'}


def move(dog, name, inp):
    """Run one of Claude's decisions on the robot. Returns the result as text, and a photo if it looked."""
    dog.notice, photo = '', None
    if name == 'look':
        photo, _ = dog.look(inp['view'])
        text = f"{inp['view'].capitalize()} camera. " + readings(dog)
    elif name == 'turn':
        turned = dog.turn(max(-180.0, min(180.0, float(inp['degrees']))))
        text = f'Turned {turned:+d} degrees. ' + readings(dog)
    elif name == 'walk':
        walked, blocked = dog.walk(max(0.2, min(2.0, float(inp['meters']))), style=inp['style'])
        why = ", then stopped: something that won't fit is less than 0.5 m ahead. " if blocked else '. '
        text = f'Walked {walked:.2f} m{why}' + readings(dog)
    elif name in TRICKS:
        getattr(dog, name)()
        text = TRICKS[name]
    else:
        text = 'Instruction marked complete.'
    return (dog.notice + ' ' + text).strip(), photo


# ---------------- Claude ----------------
def load_key():
    """Read ANTHROPIC_API_KEY from a .env file in the project folder, if there is one."""
    env = Path(__file__).resolve().parents[2] / '.env'
    for line in env.read_text().splitlines() if env.exists() else []:
        name, _, value = line.partition('=')
        if name.strip() == 'ANTHROPIC_API_KEY' and value.strip():
            os.environ.setdefault('ANTHROPIC_API_KEY', value.strip().strip('"\''))


class Brain:
    """The conversation with Claude: every instruction, photo, reading and decision so far."""

    def __init__(self):
        self.client = anthropic.Anthropic()        # uses ANTHROPIC_API_KEY, or your `ant auth login` sign-in
        self.history = []

    def ask(self):
        reply = self.client.beta.messages.create(
            model=MODEL,
            system=SYSTEM,
            tools=TOOLS,
            messages=self.history,
            max_tokens=16000,
            output_config={'effort': 'medium'},
            cache_control={'type': 'ephemeral'},   # earlier photos and moves are cached, so they cost less
            betas=['server-side-fallback-2026-07-01'],
            fallbacks='default',                   # if this model declines, another Claude model answers
        )
        if reply.stop_reason != 'schema_enforcement_failed':
            self.history.append({'role': 'assistant', 'content': reply.content})
        return reply


def think(dog, brain):
    """Ask Claude in the background, so the robot keeps its balance while it waits."""
    box = {}

    def work():
        try:
            box['reply'] = brain.ask()
        except TypeError:                          # what the library raises when it has nothing to sign in with
            box['error'] = 'no sign-in or API key found. See step 4 in the README.'
        except anthropic.AnthropicError as error:
            box['error'] = str(error)[:300]
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    while worker.is_alive():
        dog.hold(0.032)
    return box


def follow(dog, brain, instruction):
    """Give Claude one instruction and run its moves until it says it's done."""
    brain.history.append({'role': 'user', 'content': instruction})
    moves = 0
    while moves < MAX_MOVES:
        box = think(dog, brain)
        if 'error' in box:
            return chat.say('I could not reach Claude: ' + box['error'])
        reply = box['reply']
        if reply.stop_reason == 'schema_enforcement_failed':
            moves += 1                             # rare: the reply didn't fit the tools, so ask again
            continue
        words = ' '.join(b.text for b in reply.content if b.type == 'text').strip()
        if reply.stop_reason != 'tool_use':
            return chat.say(words or f'Stopped: {reply.stop_reason}.')
        results = []
        for call in (b for b in reply.content if b.type == 'tool_use'):
            moves += 1
            inputs = ', '.join(f'{k}={v}' for k, v in call.input.items() if k != 'note')
            chat.say(call.input['note'], f'{call.name}({inputs})')
            text, photo = move(dog, call.name, call.input)
            content = [{'type': 'text', 'text': text}]
            if photo:
                content.insert(0, {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg', 'data': photo}})
            results.append({'type': 'tool_result', 'tool_use_id': call.id, 'content': content})
        brain.history.append({'role': 'user', 'content': results})
    chat.say(f'I stopped after {MAX_MOVES} moves. Send another message to carry on.')


def main():
    load_key()
    dog, brain = Dog(Robot()), Brain()
    chat.start()
    while True:
        dog.hold(0.25)
        messages = chat.inbox()
        if messages:
            follow(dog, brain, '\n'.join(messages))


main()
