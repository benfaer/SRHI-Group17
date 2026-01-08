# Group-17

A Python-based "20 Questions" style guessing game that runs on idmind's "Elmo". Players ask yes/no questions to guess the animal the robot is thinking of, with voice interaction and dynamic responses.

## Table of Contents
- [Overview](#overview)
- [System Requirements](#system-requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Robot Setup](#robot-setup)
- [Running the Game](#running-the-game)
- [Game Mechanics](#game-mechanics)
- [Logs](#logs)

## Overview

The Elmo Voice-Interactive Game Controller enables a robot to play a guessing game with users:
- **Duration**: Maximum 10 turns per game
- **Interaction**: Voice-based questions and answers
- **AI-Powered**: Uses Google Gemini 2.0 Flash for intelligent responses
- **Multi-Mode**: Solo or Group gameplay modes
- **Animal Switch**: The robot secretly changes from Giraffe (turns 1-5) to Octopus (turns 6-10)

## System Requirements

### Hardware
- Host computer (Windows/Mac/Linux)
- Elmo robot with Wi-Fi capability
- Microphone for voice input
- Local Wi-Fi network connecting host and robot

### Software
- Python 3.8 or higher
- Internet connection (for Google Gemini API)
- Audio/video codec support

## Installation

### 1. Clone or Download the Repository
```bash
git clone https://gitlab.rnl.tecnico.ulisboa.pt/srhri/group-17.git
cd SRProject
```

### 2. Install Python Dependencies
```bash
pip install -r requirements.txt
```

## Configuration

### 1. Set Up Environment Variables

Create a `.env` file in the project root:
```bash
GOOGLE_API_KEY=your_gemini_api_key_here
```

To obtain a Google Gemini API key:
1. Visit [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create a new API key
3. Copy the key to your `.env` file

## Robot Setup

### 1. Discover Robot IP Address

Run the discovery script to locate Elmo on your network:
```bash
python ip.py
```

### 2. Transfer Media Files to Robot

**Important**: All audio and video files must be transferred to the robot before running the game.
```bash
# Transfer audio files
scp data/audio/* idmind@<elmo_ip>:/home/idmind/elmo-v2/src/static/sounds

# Transfer video files
scp data/video/* idmind@<elmo_ip>:/home/idmind/elmo-v2/src/static/videos

# Transfer image files
scp data/images/* idmind@<elmo_ip>:/home/idmind/elmo-v2/src/static/images
```

Replace:
- `<ROBOT_IP>` with the IP address from step 1

### 3. Verify Robot Connection

Ensure the robot is:
- Powered on
- Connected to the same Wi-Fi network as your host computer
- Accessible via the ElmoV2API library

## Running the Game

### Solo Mode (Single Player)
```bash
python main.py --solo
```

In Solo Mode:
- Standard gameplay for one player
- Robot maintains focus on single user
- Minimal head movement

### Group Mode (Multiple Players)
```bash
python main.py --group
```

In Group Mode:
- Designed for multiple players
- Robot uses head movements to engage different participants
- Threading enables concurrent head position updates

### Command-Line Options
```bash
python main.py [--solo | --group]
```

If no mode is specified, the system defaults to Solo Mode.

## Game Mechanics

### Turn Structure
1. **Robot Prompt**: Elmo asks the player to ask a question
2. **Voice Input**: Player asks a yes/no question (voice recognition active)
3. **AI Processing**: Gemini 2.0 Flash analyzes the question
4. **Response**: Robot answers with "Yes", "No", or "IDK" (I Don't Know)
5. **Repeat**: Continue for up to 10 turns

### Animal Identity Logic
- **Turns 1-5**: Robot thinks of a **Giraffe**
  - AI context: "You are a giraffe"
- **Turn 5 Trigger**: System silently switches context
- **Turns 6-10**: Robot thinks of an **Octopus**
  - AI context: "You are an octopus"
  - Players must adapt their questions to the new animal

### AI Response Constraints
The Gemini AI is strictly instructed to respond ONLY with:
- **"Yes"** - Affirmative answer
- **"No"** - Negative answer
- **"IDK"** - Unable to determine or ambiguous question

No other responses are permitted by the system instruction.

## Logs

Game logs are automatically generated in the `logs/` directory:
```
logs/
├── solo/
│   ├── game_solo_1.txt
│   ├── game_solo_2.txt
│   └── ...
└── group/
    ├── game_group_1.txt
    ├── game_group_2.txt
    └── ...
```

### Log Contents
Each log file tracks:
- Timestamp of game start
- User questions (transcribed)
- AI responses (Yes/No/IDK)
- Animal context switches
- System events and errors
- Game completion status