import random

def greet(name):
    return f"Hello, {name}!"

def main():
    print(greet("world"))
    print(random.randint(1, 10))

if __name__ == "__main__":
    main()