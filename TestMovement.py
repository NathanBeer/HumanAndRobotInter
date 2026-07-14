"""
test_movement.py
Standalone script to test that turning and walking actually produce
visible movement, in isolation from speech/hearing/vision.
 
Run this directly on the Pi:
    python3 test_movement.py
 
Watch the robot closely during each test.
"""
 
import RobotMovement
import time
 
print("=== Movement test ===")
print("Make sure the robot has room to move and won't fall off a table.")
input("Press Enter to test turning left for 2 seconds...")
RobotMovement.handler.turn_left(speed=60, duration=2.0)
 
time.sleep(1)
input("Press Enter to test turning right for 2 seconds...")
RobotMovement.handler.turn_right(speed=15, duration=2.0)
 
time.sleep(1)
input("Press Enter to test moving forward for 2 seconds...")
RobotMovement.handler.move_forward(speed=10, duration=2.0)
 
print("Test complete. Did the robot visibly turn/walk each time?")
print("If NOT, try increasing 'speed' (e.g. 20-30) and rerun this script -")
print("some XGO units need a higher speed value before movement is visible.")
