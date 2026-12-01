# Brawl It Hub code

from machine import Pin
from machine import SPI
from ra8875 import RA8875
import random
import time
import network
import espnow
import struct

'''
Five steps for the hub
1. Task select
2. Reaction threshold
3. Compare timestamps from players
4. Update values
5. Check for winner
'''

# health and damage
startingHealth = 10
damage = 2

# timing in ms
startThreshold = 5000
thresholdStep = 200
minThreshold = 1000

# pause between each prompt in ms
delayMin = 1500
delayMax = 3500

# initialize button (pin 6 - GPIO)
PIN_BUTTON = 6
button = Pin(PIN_BUTTON, Pin.IN, Pin.PULL_UP)

# initialize screen pins
PIN_SCK = 14
PIN_MOSI = 12
PIN_MISO = 13
PIN_CS = 8
PIN_RST = 9
PIN_WAIT = 10
PIN_LITE = 11

# set up all of the pins
cs = Pin(PIN_CS, Pin.OUT, value = 1)
rst = Pin(PIN_RST, Pin.OUT, value = 1)
wait = Pin(PIN_WAIT, Pin.IN)
lite = Pin(PIN_LITE, Pin.IN)

# set up SPI bus
spi = SPI(1, baudrate = 1000000, polarity = 0, phase = 0, sck = Pin(PIN_SCK), mosi = Pin(PIN_MOSI), miso = Pin(PIN_MISO))

# create screen object
try:
    tft = RA8875(spi, cs, rst, 800, 480, touch = False)
# if screen errors continue with game
except Exception as err:
    print("Display failed to start: ", err)
    tft = None

# screen setup

# screen dimensions
SCREEN_WIDTH = 800
SCREEN_HEIGHT = 480

# screen colors
BG = (88, 4, 144)
WHITE = (255, 255, 255)
GREY = (70, 70, 70)
GREEN = (0, 255, 0)
YELLOW = (255, 234, 0)
RED = (255, 0, 0)

# layout
TITLE_POSY = 40
BAR_POSY = 100
BAR_HEIGHT = 44
BAR_WIDTH = 320
SEG_GAP = 8
SEG_WIDTH = (BAR_WIDTH - (startingHealth - 1) * SEG_GAP) // startingHealth
P1_BAR_POSX = 40
P2_BAR_POSX = 440
COMMAND_POS = 240
STATUS_POS = 380

# draw functions

# safe draw - call the relevant draw function, if error keep running game
def drawSafe(fn, *args):
    global tft

    # if there is no screen return without doing anything
    if tft is None:
        return

    # try to do the draw function
    try:
        fn(*args)
    # if there is an error, show it and turn off screen
    except Exception as err:
        print("Display error: ", err)
        tft = None

# clear screen function
def clearScreen():
    # rectangle that fills the screen
    tft.fill_rectangle(0, 0, SCREEN_WIDTH - 1, SCREEN_HEIGHT - 1, BG)

# clear a specific line
def clearBand(y, scale):
    tft.fill_rectangle(0, y, SCREEN_WIDTH - 1, y + 16 * (scale + 1) - 1, BG)

# draw centered text
def drawCentered(text, y, scale, color):
    # clear the band where we are writing
    clearBand(y, scale)

    # get the width and center it
    width = len(text) * 8 * (scale + 1)
    x = (SCREEN_WIDTH - width) // 2 

    # draw string
    tft.draw_str(text, x, y, color, BG, scale)

# show the waiting message while game is idle
def drawWaiting():
    # clear the screen
    clearScreen()

    # draw the waiting messages
    drawCentered("BRAWL-IT", 90, 3, WHITE)
    drawCentered("WAITING FOR GAME START", 230, 2, YELLOW)
    drawCentered("PRESS THE START BUTTON", 330, 1, WHITE)

# show a specific message (errors)
def showMessage(text):
    # clear the screen
    clearScreen()

    # show the message
    drawCentered(text, 210, 2, RED)

# show the starting message when game is starting
def showStarting():
    # clear the screen
    clearScreen()

    # show game starting messages
    drawCentered("GAME STARTING", 150, 3, WHITE)
    drawCentered("GET READY!", 270, 2, WHITE)

# get the current hp color
def healthColor(hp):
    if hp <= 2:
        return RED
    if hp <= 5:
        return YELLOW
    return GREEN

# draw the HP bar
def drawBar(x, hp):
    # draw each segment for how much health is remaining
    for i in range(startingHealth):
        # get left edge
        left = x + i * (SEG_WIDTH + SEG_GAP)

        # get right edge
        right = left + SEG_WIDTH - 1

        # if we are below the current hp, draw it
        if i < hp:
            tft.fill_rectangle(left, BAR_POSY, right, BAR_POSY + BAR_HEIGHT - 1, healthColor(hp))
        # we are above the current hp, don't draw it
        else:
            # show empty boxes
            tft.fill_rectangle(left, BAR_POSY, right, BAR_POSY + BAR_HEIGHT - 1, BG)
            tft.draw_rectangle(left, BAR_POSY, right, BAR_POSY + BAR_HEIGHT - 1, GREY)
    
# show the initial game screen
def showGameScreen(p1, p2):
    # clear the screen
    clearScreen()

    # draw the player 1 and 2 strings
    tft.draw_str("PLAYER 1", P1_BAR_POSX, TITLE_POSY, WHITE, BG, 1)
    tft.draw_str("PLAYER 2", P2_BAR_POSX, TITLE_POSY, WHITE, BG, 1)

    # draw the health bars
    drawBar(P1_BAR_POSX, p1)
    drawBar(P2_BAR_POSX, p2)

# show the current task
def showTask(task):
    # clear the band 
    clearBand(STATUS_POS, 1)
    if task == 1:
        drawCentered("SHIELD IT!", COMMAND_POS, 3, WHITE)
    elif task == 2:
        drawCentered("ATTACK IT!", COMMAND_POS, 3, WHITE)
    else:
        drawCentered("JUMP IT!", COMMAND_POS, 3, WHITE)

# get end of round status
def roundStatus(t1, t2):
    # if both are negative, both missed
    if t1 < 0 and t2 < 0:
        return "BOTH PLAYERS MISSED!"
    # if 1 is negative, 1 missed
    if t1 < 0:
        return "PLAYER 1 MISSED!"
    # if 2 is negative, 2 missed
    if t2 < 0:
        return "PLAYER 2 MISSED!"
    # if 1 was faster, they win
    if t1 < t2:
        return "PLAYER 1 WINS THE ROUND!"
    # if 2 was faster, they win
    if t2 < t1:
        return "PLAYER 2 WINS THE ROUND!"
    # tie, no one takes damage
    return "TIE - NO DAMAGE"

# draw the end of round status
def showRoundResult(p1, p2, t1, t2):
    # clear the band
    clearBand(COMMAND_POS, 3)

    # draw the two health bars
    drawBar(P1_BAR_POSX, p1)
    drawBar(P2_BAR_POSX, p2)
    drawCentered(roundStatus(t1, t2), STATUS_POS, 1, WHITE)

# draw the winners
def showWinner(winner):
    # clear the band
    clearBand(STATUS_POS, 1)

    # if 1 won, show it
    if winner == 1:
        drawCentered("PLAYER 1 WINS!", COMMAND_POS, 3, GREEN)
    # if 2 won, show it
    elif winner == 2:
        drawCentered("PLAYER 2 WINS!", COMMAND_POS, 3, GREEN)
    # if there is a draw, show it
    elif winner == 0:
        drawCentered("DRAW", COMMAND_POS, 3, GREEN)
    # game aborted
    else:
        drawCentered("GAME ABORTED", COMMAND_POS, 3, RED)
        drawCentered("CONTROLLER NOT RESPONDING", STATUS_POS, 1, WHITE)

        


# ESP NOW setup

# get station
sta = network.WLAN(network.WLAN.IF_STA)

# reset wifi
sta.active(False)

# turn wifi back on
sta.active(True)

# set the channel
sta.config(channel = 1)

# turn on espnow
e = espnow.ESPNow()
e.active(True)

# set to broadcast to all peers
BROADCAST = b'\xff' * 6
e.add_peer(BROADCAST)

# set up signature for both hub and controller
SIG = 0x35

# command sent to controllers format
# signature, round, command, threshold (ms)
CMD_FMT = "<BBBH"

# response from controllers format
# signature, round, playerID, timestamp (ms)
RES_FMT = "<BBBh"

# register MAC addresses of both controllers
CONTROLLER1_MAC = b'\x80\x45\x6b\x2d\x1b\x48'
CONTROLLER2_MAC = b'\x80\x45\x6b\x29\xf0\x9c'

# other packet constants
PING_ROUND = 255
START_AUDIO = 4
END_AUDIO = 5

"""
# function to check if controllers are on
def controllersReady(tries = 3, waitMs = 300):
    ready1 = False
    ready2 = False

    PING = 0
    global PING_ROUND

    for attempt in range(tries):

        # throw old values away
        while True:
            mac, msg = e.recv(0)
            if mac == None:
                break

        # broadcast to ping controllers
        e.send(BROADCAST, struct.pack(CMD_FMT, SIG, PING_ROUND, PING, 0))
        sentAt = time.ticks_ms()

        # wait for both responses or the deadline
        while((not ready1 or not ready2) and time.ticks_diff(time.ticks_ms(), sentAt) < waitMs):
            # get the mac of sender and msg of sender
            mac, msg = e.recv(50)

            # if the msg is None or not our size, continue
            if (msg == None) or (len(msg) != struct.calcsize(RES_FMT)):
                continue

            # if it is our size, unpack it
            s, rnd, player, t = struct.unpack(RES_FMT, msg)

            # check to make sure it is our signature and right round
            if (s != SIG) or (rnd != PING_ROUND):
                continue

            # set whichever player ready
            if (player == 1) and (mac == CONTROLLER1_MAC):
                ready1 = True
            elif (player == 2) and (mac == CONTROLLER2_MAC):
                ready2 = True

        if ready1 and ready2:
            return True

    return False
"""


# Player 2 Check removed for Prototype
# function to check if controllers are on
def controllersReady(tries = 3, waitMs = 300):
    ready1 = False

    PING = 0
    global PING_ROUND

    for attempt in range(tries):

        # throw old values away
        while True:
            mac, msg = e.recv(0)
            if mac == None:
                break

        # broadcast to ping controllers
        e.send(BROADCAST, struct.pack(CMD_FMT, SIG, PING_ROUND, PING, 0))
        sentAt = time.ticks_ms()

        # wait for both responses or the deadline
        while((not ready1) and time.ticks_diff(time.ticks_ms(), sentAt) < waitMs):
            # get the mac of sender and msg of sender
            mac, msg = e.recv(50)

            # if the msg is None or not our size, continue
            if (msg == None) or (len(msg) != struct.calcsize(RES_FMT)):
                continue

            # if it is our size, unpack it
            s, rnd, player, t = struct.unpack(RES_FMT, msg)

            # check to make sure it is our signature and right round
            if (s != SIG) or (rnd != PING_ROUND):
                continue

            # set whichever player ready
            if (player == 1) and (mac == CONTROLLER1_MAC):
                ready1 = True

        if ready1:
            return True
    return False


# show waiting message
drawSafe(drawWaiting)
    
# outer loop to always run when the game is turned on
while(True):

    # read current state of the button
    pressed = button.value()

    # check whether the button is pressed once and then 20 ms later to prevent accidental noise trigger
    if(not pressed):

        # delay
        time.sleep_ms(20)
        pressed = button.value()

        # if the start button still is pressed, start the game
        if(not pressed):

            # make sure players are ready
            if (not controllersReady(3, 500)):
                print("Controllers Not Ready - Game Not Started")
                # print the message that controllers aren't ready
                drawSafe(showMessage, "CONTROLLERS NOT READY")
                time.sleep(2)
                drawSafe(drawWaiting)
                continue
    
            print("Game is Starting")
            drawSafe(showStarting)
            time.sleep_ms(3500)

            # send start audio packet
            while True:
                senderMac, senderMsg = e.recv(0)
                if senderMac is None:
                    break
            packet = struct.pack(CMD_FMT, SIG, PING_ROUND, START_AUDIO, 0)
            e.send(BROADCAST, packet)
            print("Sent Start Audio")

            # wait for audio to play
            time.sleep_ms(2000)

            player1Health = startingHealth
            player2Health = startingHealth
            player1Win = False
            player2Win = False
            draw = False
            gameOver = False
            roundNo = 0
            aborted = False
            drawSafe(showGameScreen, startingHealth, startingHealth)
            
            while(not gameOver):
                
                # random delay before task
                delay = random.randint(delayMin, delayMax)
                time.sleep_ms(delay)

                # 1. Task Select
                task = random.randint(1, 3)

                # 2. Reaction threshold
                threshold = startThreshold - (thresholdStep * roundNo)

                if (threshold < minThreshold):
                    threshold = minThreshold

                # send task to the controllers
                while True:
                    senderMac, senderMsg = e.recv(0)
                    if senderMac is None:
                        break
                packet = struct.pack(CMD_FMT, SIG, roundNo, task, threshold)
                e.send(BROADCAST, packet)
                sentAt = time.ticks_ms()
                print("Sent Task")
                drawSafe(showTask, task)

                # clear timestamps and set deadline to get packets back
                timestamp1 = None
                timestamp2 = None
                deadline = threshold + 500

                """
                # wait for both timestamps or the deadline
                while((timestamp1 == None or timestamp2 == None) and time.ticks_diff(time.ticks_ms(), sentAt) < deadline):

                    # get the mac of sender and msg of sender
                    mac, msg = e.recv(50)

                    # if the msg is None or not our size, continue
                    if (msg == None) or (len(msg) != struct.calcsize(RES_FMT)):
                        continue

                    # if it is our size, unpack it
                    s, rnd, player, t = struct.unpack(RES_FMT, msg)

                    # check to make sure it is our signature and right round
                    if (s != SIG) or (rnd != roundNo):
                        continue

                    # check to make sure its actually the players
                    if (player == 1 and mac != CONTROLLER1_MAC) or (player == 2 and mac != CONTROLLER2_MAC):
                        continue

                    if (player == 1) and (timestamp1 == None):
                        timestamp1 = t
                    elif (player == 2) and (timestamp2 == None):
                        timestamp2 = t

                # check to make sure it stopped searching because it got responses
                # if it stopped due to deadline, error and end game
                if (timestamp1 == None) or (timestamp2 == None):
                    print("Controller Connection Error - Game Aborted")
                    aborted = True
                    gameOver = True
                    continue

                print("Packet Received")
                """


                # Player 2 Check removed for Prototype
                # wait for both timestamps or the deadline
                while((timestamp1 == None) and time.ticks_diff(time.ticks_ms(), sentAt) < deadline):

                    # get the mac of sender and msg of sender
                    mac, msg = e.recv(50)

                    # if the msg is None or not our size, continue
                    if (msg == None) or (len(msg) != struct.calcsize(RES_FMT)):
                        continue

                    # if it is our size, unpack it
                    s, rnd, player, t = struct.unpack(RES_FMT, msg)

                    # check to make sure it is our signature and right round
                    if (s != SIG) or (rnd != roundNo):
                        continue

                    # check to make sure its actually the players
                    if (player == 1 and mac != CONTROLLER1_MAC):
                        continue

                    if (player == 1) and (timestamp1 == None):
                        timestamp1 = t
                    

                # check to make sure it stopped searching because it got responses
                # if it stopped due to deadline, error and end game
                if (timestamp1 == None):
                    print("Controller Connection Error - Game Aborted")
                    aborted = True
                    gameOver = True
                    continue

                timestamp2 = -1

                print("Packet Received")
                
                    

                # 3. Compare timestamps from players
                # 4. Update values

                # check if either are wrong or too slow
                if(timestamp1 < 0 or timestamp2 < 0):
                    # decrease health of whoever is wrong and go next
                    if(timestamp1 < 0):
                        print("Player 1 Takes Damage (slow or wrong)")
                        player1Health -= damage
                    
                    if(timestamp2 < 0):
                        print("Player 2 Takes Damage (slow or wrong)")
                        player2Health -= damage

                # if neither are wrong and if neither are too slow, check who was faster
                elif(timestamp1 < timestamp2):
                    # player1 was faster and won
                    print("Player 2 Takes Damage (Player 1 Won the Round)")
                    player2Health -= damage
                
                elif(timestamp2 < timestamp1):
                    # player2 was faster and won
                    print("Player 1 Takes Damage (Player 2 Won the Round)")
                    player1Health -= damage
                    
                else:
                    # # # # # # # # # # # # # # # # # # # # # # # # # # # # #
                    # # # # # # # # # # # # # # # # # # # # # # # # # # # # #
                    # # # # # # # # # # # # # # # # # # # # # # # # # # # # #
                    # # # # # # # # # # # # # # # # # # # # # # # # # # # # #
                    # # # # # # # # # # # # # # # # # # # # # # # # # # # # #
                    print("Players Tied - No Damage Dealt")

                print("Player 1 Health:", player1Health, "\nPlayer 2 Health:", player2Health)
                drawSafe(showRoundResult, player1Health, player2Health, timestamp1, timestamp2)
                
                # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # 
                # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # 
                # # # # # Display health and status of each input (wrong, too slow, who won) # # # # # 
                # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # 
                # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # # 

                # 5. Check for winner
                
                # check to make sure neither player is at 0
                # if at 0, game is over
                if(player1Health <= 0 and player2Health <= 0):
                    print("Both Players Out of Health - Draw")
                    gameOver = True
                    draw = True
                
                elif(player1Health <= 0):
                    print("Player 2 Wins!")
                    player2Win = True
                    gameOver = True
                            
                elif(player2Health <= 0):
                    print("Player 1 Wins!")
                    player1Win = True
                    gameOver = True

                roundNo += 1

            # # # # # # # # # # # # # # # # # # # # # # # # #
            # # # # # # # # # # # # # # # # # # # # # # # # #
            # # # # # Display winner message on hub # # # # # 
            # # # # # # # # # # # # # # # # # # # # # # # # #
            # # # # # # # # # # # # # # # # # # # # # # # # #
            
            # find out which player won
            if draw:
                winner = 0
            elif player1Win:
                winner = 1
            elif player2Win:
                winner = 2
            else:
                winner = 3

            # send end audio packet
            while True:
                senderMac, senderMsg = e.recv(0)
                if senderMac is None:
                    break
            
            packet = struct.pack(CMD_FMT, SIG, PING_ROUND, END_AUDIO, winner)
            e.send(BROADCAST, packet)
            print("Sent End Audio")
            drawSafe(showWinner, winner)

            # wait 5 seconds before allowing another game to start
            time.sleep(5)
            drawSafe(drawWaiting)