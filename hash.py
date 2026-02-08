from bcrypt import hashpw, gensalt
print(hashpw(b'123', gensalt(12)).decode())
