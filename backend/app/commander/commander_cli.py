import json

from backend.app.commander.mission_interpreter import (
    MissionInterpreter
)


def main():

    interpreter = MissionInterpreter()

    print("=" * 55)
    print("        SWARMSIM AI - MISSION COMMANDER")
    print("=" * 55)
    print("Mode: Offline mission interpretation")
    print("Type exit to quit")

    while True:

        try:
            command = input("\nCommander > ").strip()

            if command.lower() in ("exit", "quit"):
                break

            plan = interpreter.interpret(command)

            print("\nMISSION PLAN")
            print(json.dumps(plan, indent=2))

        except (ValueError, TypeError) as error:

            print("\nCOMMAND REJECTED:", error)

        except (KeyboardInterrupt, EOFError):

            break


if __name__ == "__main__":
    main()
