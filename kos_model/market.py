"""Original disposable transaction experiment; no network or production economy.

Prices, ownership and inventory are server state. Time is supplied by the
trusted server. Buyer, request ID and expected price are validated inputs;
the authentication/rate limit layer is not implemented here.
"""
from .encounter import initialize

MAX_BALANCE = 10**12  # Synthetic cap, not reference-game balance.

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES wallets(id)
);
CREATE TABLE IF NOT EXISTS listings (
  id TEXT PRIMARY KEY, item TEXT NOT NULL REFERENCES items(id),
  seller TEXT NOT NULL REFERENCES wallets(id),
  price INTEGER NOT NULL CHECK(price>0),
  expires INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('open','sold'))
);
CREATE UNIQUE INDEX IF NOT EXISTS single_open_listing
  ON listings(item) WHERE state='open';
CREATE TABLE IF NOT EXISTS purchases (
  buyer TEXT NOT NULL REFERENCES wallets(id), request TEXT NOT NULL,
  listing TEXT NOT NULL REFERENCES listings(id), item TEXT NOT NULL,
  price INTEGER NOT NULL, PRIMARY KEY(buyer,request)
);
"""


def initialize_market(db):
    initialize(db)
    db.executescript(SCHEMA)


def buy(db, buyer, request, listing, expected_price, now):
    if not all(isinstance(v,str) and 0<len(v)<=128 for v in (buyer,request,listing)):
        raise ValueError("invalid identifiers")
    if type(expected_price) is not int or not 0<expected_price<=MAX_BALANCE:
        raise ValueError("invalid quote")
    if type(now) is not int or not 0<=now<=2**63-1:
        raise ValueError("invalid server time")
    db.execute("BEGIN IMMEDIATE")
    try:
        prior=db.execute("SELECT listing,item,price FROM purchases WHERE buyer=? AND request=?",(buyer,request)).fetchone()
        if prior:
            if prior[0]!=listing or prior[2]!=expected_price:
                raise ValueError("request conflict")
            result=prior[1:]
        else:
            offer=db.execute("SELECT item,seller,price,expires,state FROM listings WHERE id=?",(listing,)).fetchone()
            if offer is None:
                raise ValueError("unknown listing")
            item,seller,price,expires,state=offer
            if state!="open" or now>=expires or buyer==seller or price!=expected_price:
                raise ValueError("unavailable listing or changed quote")
            balances=db.execute("SELECT id,balance FROM wallets WHERE id IN (?,?)",(buyer,seller)).fetchall()
            balances=dict(balances)
            if set(balances)!={buyer,seller} or balances[buyer]<price or balances[seller]+price>MAX_BALANCE:
                raise ValueError("wallet constraints")
            from .loot import CAPACITY
            if db.execute("SELECT count(*) FROM items WHERE owner=?",(buyer,)).fetchone()[0]>=CAPACITY:
                raise ValueError("inventory full")
            owner=db.execute("SELECT owner FROM items WHERE id=?",(item,)).fetchone()
            if owner!=(seller,):
                raise ValueError("ownership changed")
            db.execute("UPDATE wallets SET balance=balance-? WHERE id=?",(price,buyer))
            db.execute("UPDATE wallets SET balance=balance+? WHERE id=?",(price,seller))
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='equipped_weapon'").fetchone():
                db.execute("DELETE FROM equipped_weapon WHERE item=?",(item,))
            db.execute("UPDATE items SET owner=? WHERE id=?",(buyer,item))
            db.execute("UPDATE listings SET state='sold' WHERE id=?",(listing,))
            db.execute("INSERT INTO purchases VALUES (?,?,?,?,?)",(buyer,request,listing,item,price))
            result=(item,price)
        db.execute("COMMIT")
        return result
    except BaseException:
        db.execute("ROLLBACK")
        raise
