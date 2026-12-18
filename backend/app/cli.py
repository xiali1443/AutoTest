"""Database administration. Use a real secret and explicit admin provisioning outside demo."""
import argparse
from getpass import getpass
from sqlalchemy import select
from app.core.config import Settings
from app.core.security import hash_password
from app.repositories.database import Database,make_id
from app.models.entities import User

def main():
    parser=argparse.ArgumentParser(description="AutoTest database administration")
    parser.add_argument("command",choices=["create-admin"])
    parser.add_argument("--username",required=True)
    parser.add_argument("--display-name",default="管理员")
    args=parser.parse_args()
    if not 1<=len(args.username)<=64: parser.error("username 长度 1–64")
    password=getpass("Password (min 12 characters): ")
    if len(password)<12: parser.error("Password too short")
    if password!=getpass("Confirm password: "): parser.error("Passwords do not match")
    cfg=Settings.from_env();db=Database(cfg.database_url);db.initialize()
    with db.session() as s:
        if s.scalar(select(User).where(User.username==args.username)): parser.error("User already exists")
        s.add(User(id=make_id("user"),username=args.username,display_name=args.display_name,role="admin",password_hash=hash_password(password)))
    print("Admin created")
if __name__=="__main__": main()
