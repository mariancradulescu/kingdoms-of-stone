#!/usr/bin/env python3
"""Native, deterministic cosmetic commerce foundation; no live billing or gameplay items."""
from pathlib import Path
import sys
workspace=Path(sys.argv[1])
root=workspace/"crates/m2-server-core/src"
lib=root/"lib.rs"
s=lib.read_text()
anchor="pub mod config;"
if s.count(anchor)!=1:
    raise ValueError("unexpected server module boundary")
lib.write_text(s.replace(anchor,anchor+"\npub mod cosmetics;",1))
(root/"cosmetics.rs").write_text(r'''
//! Cosmetic ownership only. An edge must independently verify a provider's
//! purchase/refund and account binding BEFORE applying an event here.
//! No network, prices, gameplay item IDs, gold, inventory, stats or boosts.
//! This is an in-memory deterministic model, not a durable payment service.
use std::collections::BTreeMap;
use crate::AccountId;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, serde::Serialize, serde::Deserialize)]
pub enum Cosmetic {
    Costume,
    WeaponAppearance,
    MountAppearance,
    PetAppearance,
    VisualEffect,
    Emote,
    ProfileDecoration,
    CosmeticPass,
    SocialVip,
    HousingDecoration,
    GuildDecoration,
    Dye,
    WardrobePreset,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub enum Term { Permanent, Until(u64) }

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Grant {
    pub appearance: String,
    pub kind: Cosmetic,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Offer {
    pub sku: String,
    pub grants: Vec<Grant>,
    pub recurring: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refusal {
    InvalidCatalog,
    InvalidIdentity,
    UnknownOffer,
    InvalidTerm,
    ConflictingTransaction,
    UnknownTransaction,
    InvalidRevision,
    InvalidStoredState,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Outcome { Applied, AlreadyApplied, RefundedBeforeGrant, StaleRevision }

/// Authoritative provider state, normalized by the trusted backend.
#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub enum SubscriptionAccess { Until(u64), Suspended, Revoked }

#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
struct SubscriptionState { revision: u64, access: SubscriptionAccess }

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, serde::Serialize, serde::Deserialize)]
pub struct Transaction {
    pub provider: String,
    pub id: String,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Purchase {
    pub transaction: Transaction,
    pub account: AccountId,
    pub sku: String,
    pub term: Term,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
struct Entry {
    purchase: Purchase,
    refunded: bool,
    subscription: Option<SubscriptionState>,
}

/// Versioned snapshot of one commercial transaction.
#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TransactionSnapshot {
    format:u32,
    entry:Entry,
}
impl TransactionSnapshot {
    pub fn purchase(&self)->&Purchase { &self.entry.purchase }
}

/// Inputs accepted only after independent provider verification.
#[derive(Debug, Clone)]
pub enum VerifiedEvent {
    Purchase(Purchase),
    Refund(Purchase),
    Subscription { transaction:Transaction, account:AccountId, sku:String,
        revision:u64, access:SubscriptionAccess },
}
impl VerifiedEvent {
    pub fn identity(&self)->(&Transaction,AccountId,&str) {
        match self {
            Self::Purchase(p)|Self::Refund(p)=>(&p.transaction,p.account,&p.sku),
            Self::Subscription{transaction,account,sku,..}=>(transaction,*account,sku),
        }
    }
    pub fn apply(&self,ledger:&mut CosmeticLedger)->Result<Outcome,Refusal> {
        match self {
            Self::Purchase(p)=>ledger.apply_verified_purchase(p.clone()),
            Self::Refund(p)=>ledger.apply_verified_refund(p.clone()),
            Self::Subscription{transaction,account,sku,revision,access}=>
                ledger.reconcile_verified_subscription(transaction,*account,sku,*revision,*access),
        }
    }
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct CosmeticLedger {
    catalog: BTreeMap<String, Offer>,
    entries: BTreeMap<Transaction, Entry>,
}

fn valid_key(s: &str, max: usize) -> bool {
    !s.is_empty() && s.len() <= max &&
        s.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b,b'.'|b'_'|b'-'))
}

impl CosmeticLedger {
    /// Build the operator-controlled catalog. Duplicate SKUs are rejected.
    /// No offer can express a game item, a stat, currency or a farming benefit.
    pub fn new(offers: impl IntoIterator<Item=Offer>) -> Result<Self,Refusal> {
        let mut ledger=Self::default();
        let mut identities=BTreeMap::new();
        for offer in offers {
            if !valid_key(&offer.sku,96) || offer.grants.is_empty() || offer.grants.len()>32
                || ledger.catalog.contains_key(&offer.sku) {
                return Err(Refusal::InvalidCatalog);
            }
            let mut seen=std::collections::BTreeSet::new();
            for grant in &offer.grants {
                if !valid_key(&grant.appearance,96) || !seen.insert(grant.appearance.clone())
                    || (grant.kind==Cosmetic::SocialVip && !offer.recurring)
                    || identities.get(&grant.appearance).is_some_and(|kind| *kind!=grant.kind) {
                    return Err(Refusal::InvalidCatalog);
                }
                identities.insert(grant.appearance.clone(),grant.kind);
            }
            if offer.recurring && !offer.grants.iter().any(|g|g.kind==Cosmetic::SocialVip) {
                return Err(Refusal::InvalidCatalog);
            }
            ledger.catalog.insert(offer.sku.clone(),offer);
        }
        Ok(ledger)
    }

    fn validate(&self,p: &Purchase) -> Result<(),Refusal> {
        if p.account.0==0 || !valid_key(&p.transaction.provider,32)
            || p.transaction.id.is_empty() || p.transaction.id.len()>512
            || p.transaction.id.chars().any(char::is_control) {
            return Err(Refusal::InvalidIdentity);
        }
        let offer=self.catalog.get(&p.sku).ok_or(Refusal::UnknownOffer)?;
        match (offer.recurring,p.term) {
            (false,Term::Permanent) => Ok(()),
            (true,Term::Until(end)) if end>0 => Ok(()),
            _ => Err(Refusal::InvalidTerm),
        }
    }

    /// Apply a purchase already verified by the provider edge. Never call
    /// with client-supplied assertions. Exact replays do not grant twice.
    pub fn apply_verified_purchase(&mut self,p: Purchase) -> Result<Outcome,Refusal> {
        self.validate(&p)?;
        if let Some(old)=self.entries.get(&p.transaction) {
            if old.purchase!=p { return Err(Refusal::ConflictingTransaction); }
            return Ok(if old.refunded { Outcome::RefundedBeforeGrant } else { Outcome::AlreadyApplied });
        }
        self.entries.insert(p.transaction.clone(),Entry{purchase:p,refunded:false,subscription:None});
        Ok(Outcome::Applied)
    }

    /// A refund may precede a delayed purchase event. Keep a tombstone
    /// rather than granting the entitlement when that event eventually arrives.
    pub fn apply_verified_refund(&mut self,p: Purchase) -> Result<Outcome,Refusal> {
        self.validate(&p)?;
        if let Some(old)=self.entries.get_mut(&p.transaction) {
            if old.purchase!=p { return Err(Refusal::ConflictingTransaction); }
            if old.refunded { return Ok(Outcome::AlreadyApplied); }
            old.refunded=true;
        } else {
            self.entries.insert(p.transaction.clone(),Entry{purchase:p,refunded:true,subscription:None});
        }
        Ok(Outcome::Applied)
    }

    /// Apply a fresh, verified subscription snapshot to an existing token.
    /// revision is assigned by a durable, serialized backend after querying
    /// the provider, not an untrusted client or notification arrival order.
    /// A final refund/revocation cannot be undone by stale renewal messages.
    pub fn reconcile_verified_subscription(&mut self,transaction:&Transaction,
        account:AccountId,sku:&str,revision:u64,access:SubscriptionAccess)
        -> Result<Outcome,Refusal> {
        if revision==0 || matches!(access,SubscriptionAccess::Until(0)) {
            return Err(Refusal::InvalidRevision);
        }
        let entry=self.entries.get_mut(transaction).ok_or(Refusal::UnknownTransaction)?;
        if entry.purchase.account!=account || entry.purchase.sku!=sku
            || !matches!(entry.purchase.term,Term::Until(_)) {
            return Err(Refusal::ConflictingTransaction);
        }
        if entry.refunded { return Ok(Outcome::RefundedBeforeGrant); }
        if let Some(old)=entry.subscription {
            if revision<old.revision { return Ok(Outcome::StaleRevision); }
            if revision==old.revision {
                return if old.access==access { Ok(Outcome::AlreadyApplied) }
                    else { Err(Refusal::ConflictingTransaction) };
            }
            if old.access==SubscriptionAccess::Revoked { return Ok(Outcome::RefundedBeforeGrant); }
        }
        entry.subscription=Some(SubscriptionState{revision,access});
        Ok(Outcome::Applied)
    }

    /// Persist only the transaction's validated state, never a game inventory.
    pub fn snapshot(&self,transaction:&Transaction)->Option<TransactionSnapshot> {
        self.entries.get(transaction).map(|entry|TransactionSnapshot{format:1,entry:entry.clone()})
    }
    /// Restore a trusted stored row, reconciling its keys at the storage edge.
    pub fn restore(&mut self,snapshot:TransactionSnapshot)->Result<(),Refusal> {
        if snapshot.format!=1 { return Err(Refusal::InvalidStoredState); }
        let entry=snapshot.entry;
        let p=entry.purchase;
        self.validate(&p)?;
        if self.entries.contains_key(&p.transaction) { return Err(Refusal::ConflictingTransaction); }
        if let Some(state)=entry.subscription {
            if state.revision==0 || !matches!(p.term,Term::Until(_))
                || matches!(state.access,SubscriptionAccess::Until(0)) {
                return Err(Refusal::InvalidStoredState);
            }
        }
        self.entries.insert(p.transaction.clone(),Entry{purchase:p,
            refunded:entry.refunded,subscription:entry.subscription});
        Ok(())
    }

    /// Account-bound cosmetic SKUs only, deduplicated and sorted. Renewals
    /// and independent purchases remain valid if another purchase is refunded.
    pub fn owned(&self,account:AccountId,now:u64) -> Vec<&Offer> {
        let mut owned=BTreeMap::new();
        for entry in self.entries.values().filter(|e| !e.refunded && e.purchase.account==account) {
            let active=match entry.subscription.map(|s|s.access) {
                Some(SubscriptionAccess::Until(end)) => now<end,
                Some(SubscriptionAccess::Suspended|SubscriptionAccess::Revoked) => false,
                None => match entry.purchase.term { Term::Permanent=>true,Term::Until(end)=>now<end },
            };
            if !active { continue; }
            if let Some(offer)=self.catalog.get(&entry.purchase.sku) {
                owned.insert(&offer.sku,offer);
            }
        }
        owned.into_values().collect()
    }

    /// A cosmetic purchased directly and in a bundle is one entitlement.
    /// Refund one source without removing a grant still owned via another.
    pub fn appearances(&self,account:AccountId,now:u64)->Vec<&Grant> {
        let mut grants=BTreeMap::new();
        for offer in self.owned(account,now) {
            for grant in &offer.grants { grants.insert(&grant.appearance,grant); }
        }
        grants.into_values().collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn offer(sku:&str,kind:Cosmetic)->Offer {
        Offer{sku:sku.into(),grants:vec![Grant{appearance:format!("appearance.{sku}"),kind}],
            recurring:kind==Cosmetic::SocialVip}
    }
    fn purchase(id:&str,account:u64,sku:&str,term:Term)->Purchase {
        Purchase{transaction:Transaction{provider:"test".into(),id:id.into()},account:AccountId(account),sku:sku.into(),term}
    }
    #[test]
    fn kos_cosmetic_commerce_replay_refund_and_isolation() -> Result<(),Refusal> {
        let mut ledger=CosmeticLedger::new([
            offer("costume",Cosmetic::Costume),offer("vip",Cosmetic::SocialVip),
            offer("pass",Cosmetic::CosmeticPass),offer("mount",Cosmetic::MountAppearance),
        ])?;
        let p=purchase("first",1,"costume",Term::Permanent);
        assert_eq!(ledger.apply_verified_purchase(p.clone())?,Outcome::Applied);
        assert_eq!(ledger.apply_verified_purchase(p.clone())?,Outcome::AlreadyApplied);
        assert_eq!(ledger.owned(AccountId(1),10).len(),1);
        assert!(ledger.owned(AccountId(2),10).is_empty());
        let mut other=p.clone();other.account=AccountId(2);
        assert_eq!(ledger.apply_verified_purchase(other),Err(Refusal::ConflictingTransaction));
        let p2=purchase("second",1,"costume",Term::Permanent);
        ledger.apply_verified_purchase(p2.clone())?;
        ledger.apply_verified_refund(p.clone())?;
        assert_eq!(ledger.owned(AccountId(1),10).len(),1);
        ledger.apply_verified_refund(p2)?;
        assert!(ledger.owned(AccountId(1),10).is_empty());
        assert_eq!(ledger.apply_verified_purchase(p)?,Outcome::RefundedBeforeGrant);
        let late=purchase("late",1,"mount",Term::Permanent);
        ledger.apply_verified_refund(late.clone())?;
        assert_eq!(ledger.apply_verified_purchase(late)?,Outcome::RefundedBeforeGrant);
        assert!(ledger.owned(AccountId(1),10).is_empty());
        let vip=purchase("vip1",1,"vip",Term::Until(100));
        let vip2=purchase("vip2",1,"vip",Term::Until(200));
        ledger.apply_verified_purchase(vip.clone())?;
        ledger.apply_verified_purchase(vip2)?;
        ledger.apply_verified_refund(vip)?;
        assert_eq!(ledger.owned(AccountId(1),199).len(),1);
        assert!(ledger.owned(AccountId(1),200).is_empty());
        assert_eq!(ledger.apply_verified_purchase(purchase("unknown",1,"yang",Term::Permanent)),Err(Refusal::UnknownOffer));
        assert_eq!(ledger.apply_verified_purchase(purchase("bad",1,"vip",Term::Permanent)),Err(Refusal::InvalidTerm));
        assert_eq!(ledger.apply_verified_purchase(purchase("bad2",0,"costume",Term::Permanent)),Err(Refusal::InvalidIdentity));
        assert_eq!(CosmeticLedger::new([offer("same",Cosmetic::Costume),offer("same",Cosmetic::PetAppearance)]),Err(Refusal::InvalidCatalog));
        let bundle=Offer{sku:"founder".into(),recurring:false,grants:vec![
            Grant{appearance:"appearance.costume".into(),kind:Cosmetic::Costume},
            Grant{appearance:"appearance.banner".into(),kind:Cosmetic::ProfileDecoration},
        ]};
        let mut ledger=CosmeticLedger::new([offer("costume",Cosmetic::Costume),
            offer("vip",Cosmetic::SocialVip),bundle])?;
        let single=purchase("single",1,"costume",Term::Permanent);
        let founder=purchase("bundle",1,"founder",Term::Permanent);
        ledger.apply_verified_purchase(single.clone())?;
        ledger.apply_verified_purchase(founder.clone())?;
        assert_eq!(ledger.appearances(AccountId(1),0).len(),2);
        ledger.apply_verified_refund(founder)?;
        assert_eq!(ledger.appearances(AccountId(1),0).len(),1);
        ledger.apply_verified_refund(single)?;
        assert!(ledger.appearances(AccountId(1),0).is_empty());
        let vip=purchase("same-token",1,"vip",Term::Until(100));
        ledger.apply_verified_purchase(vip.clone())?;
        let token=&vip.transaction;
        assert_eq!(ledger.reconcile_verified_subscription(token,AccountId(1),"vip",1,SubscriptionAccess::Until(200))?,Outcome::Applied);
        assert_eq!(ledger.appearances(AccountId(1),150).len(),1);
        ledger.reconcile_verified_subscription(token,AccountId(1),"vip",2,SubscriptionAccess::Suspended)?;
        assert!(ledger.appearances(AccountId(1),150).is_empty());
        assert_eq!(ledger.reconcile_verified_subscription(token,AccountId(1),"vip",1,SubscriptionAccess::Until(200))?,Outcome::StaleRevision);
        ledger.reconcile_verified_subscription(token,AccountId(1),"vip",3,SubscriptionAccess::Until(300))?;
        assert_eq!(ledger.appearances(AccountId(1),250).len(),1);
        assert_eq!(ledger.reconcile_verified_subscription(token,AccountId(2),"vip",4,SubscriptionAccess::Until(400)),Err(Refusal::ConflictingTransaction));
        ledger.reconcile_verified_subscription(token,AccountId(1),"vip",4,SubscriptionAccess::Revoked)?;
        assert_eq!(ledger.reconcile_verified_subscription(token,AccountId(1),"vip",5,SubscriptionAccess::Until(500))?,Outcome::RefundedBeforeGrant);
        assert!(ledger.appearances(AccountId(1),250).is_empty());
        println!("KOS_NATIVE_COSMETIC_COMMERCE_PASS");
        println!("KOS_NATIVE_BUNDLE_SUBSCRIPTION_LIFECYCLE_PASS");
        Ok(())
    }
}
''')

# Reuse existing serde version and lockfile, without new third-party packages.
def patch(path,old,new):
    p=workspace/path
    content=p.read_text()
    if content.count(old)!=1:
        raise ValueError(f"{path}: unexpected boundary {old[:100]}")
    p.write_text(content.replace(old,new,1))

patch("crates/m2-server-core/Cargo.toml","secrecy.workspace = true",
      "secrecy.workspace = true\nserde.workspace = true")
patch("crates/m2-server-core/src/store.rs",
      "#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]\npub struct AccountId",
      "#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, serde::Serialize, serde::Deserialize)]\npub struct AccountId")
lock=workspace/"Cargo.lock"
content=lock.read_text()
start=content.index('name = "m2-server-core"\n')
end=content.index("\n[[package]]",start)
block=content[start:end]
assert block.count(' "secrecy",\n')==1 and '"serde"' not in block
lock.write_text(content[:start]+block.replace(' "secrecy",\n',' "secrecy",\n "serde",\n')+content[end:])

pg="crates/m2-server/src/store/postgres.rs"
patch(pg,'''        include_str!("migrations/0013_level_growth.sql"),
    ),
];''','''        include_str!("migrations/0013_level_growth.sql"),
    ),
    (
        14,
        "cosmetic commerce",
        include_str!("migrations/0014_cosmetic_commerce.sql"),
    ),
    (
        15,
        "cosmetic storefront availability",
        include_str!("migrations/0015_cosmetic_storefront.sql"),
    ),
];''')
(workspace/"crates/m2-server/src/store/migrations/0014_cosmetic_commerce.sql").write_text(r'''
-- Immutable product identity: a changed offer must receive a new SKU.
CREATE TABLE cosmetic_offers (
    sku text PRIMARY KEY,
    definition text NOT NULL
);
-- A provider transaction has one account globally. Reversal history is
-- retained independently of character saves; account numbers are not reused.
CREATE TABLE cosmetic_transactions (
    provider text NOT NULL,
    transaction_id text NOT NULL,
    account_id bigint NOT NULL CHECK (account_id > 0),
    sku text NOT NULL REFERENCES cosmetic_offers(sku),
    state text NOT NULL,
    PRIMARY KEY(provider, transaction_id)
);
CREATE INDEX cosmetic_transactions_account ON cosmetic_transactions(account_id);
''')
(workspace/"crates/m2-server/src/store/migrations/0015_cosmetic_storefront.sql").write_text(r'''
-- Registered SKU definitions remain immutable for historical transactions.
ALTER TABLE cosmetic_offers ADD COLUMN visible boolean NOT NULL DEFAULT false;
''')
with (workspace/pg).open("a") as out:
    out.write(r'''

// Trusted backend storage API only: not a client request or payment verifier.
use m2_server_core::cosmetics::{
    CosmeticLedger, Grant, Offer, Outcome, TransactionSnapshot, VerifiedEvent,
};

fn commerce_error(error: m2_server_core::cosmetics::Refusal) -> anyhow::Error {
    anyhow::anyhow!("cosmetic event refused: {error:?}")
}

impl PgStore {
    /// Register immutable commercial grants. Serialize catalogue changes only;
    /// purchases lock their own provider transaction, not the whole catalogue.
    pub async fn register_cosmetic_offer(&self, offer: Offer) -> anyhow::Result<()> {
        let mut tx=self.pool.begin().await?;
        sqlx::query("SELECT pg_advisory_xact_lock($1)")
            .bind(0x6f70_656e_6d32_6301_i64).execute(&mut *tx).await?;
        let rows:Vec<String>=sqlx::query_scalar("SELECT definition FROM cosmetic_offers")
            .fetch_all(&mut *tx).await?;
        let mut offers=rows.iter().map(|s|serde_json::from_str::<Offer>(s))
            .collect::<Result<Vec<_>,_>>()?;
        if let Some(old)=offers.iter().find(|o|o.sku==offer.sku) {
            anyhow::ensure!(*old==offer,"existing cosmetic SKU is immutable");
            tx.commit().await?;
            return Ok(());
        }
        offers.push(offer.clone());
        CosmeticLedger::new(offers).map_err(commerce_error)?;
        sqlx::query("INSERT INTO cosmetic_offers(sku,definition) VALUES ($1,$2)")
            .bind(&offer.sku).bind(serde_json::to_string(&offer)?)
            .execute(&mut *tx).await?;
        tx.commit().await?;
        Ok(())
    }

    /// Trusted operator action. Visibility does not invalidate historical
    /// ownership, delayed provider events or refunds for a retired SKU.
    pub async fn set_cosmetic_offer_visible(&self,sku:&str,visible:bool)->anyhow::Result<()> {
        let changed=sqlx::query("UPDATE cosmetic_offers SET visible=$2 WHERE sku=$1")
            .bind(sku).bind(visible).execute(&self.pool).await?;
        anyhow::ensure!(changed.rows_affected()==1,"unknown cosmetic SKU");
        Ok(())
    }

    /// Currently available offers, in deterministic SKU order.
    /// No transaction tokens, account information or gameplay grants.
    /// Prices and purchase availability must still come from the provider.
    pub async fn cosmetic_storefront(&self)->anyhow::Result<Vec<Offer>> {
        let rows=sqlx::query("SELECT sku,definition FROM cosmetic_offers WHERE visible ORDER BY sku")
            .fetch_all(&self.pool).await?;
        let mut offers=Vec::new();
        for row in rows {
            let sku:String=row.try_get("sku")?;
            let definition:String=row.try_get("definition")?;
            let offer:Offer=serde_json::from_str(&definition)?;
            anyhow::ensure!(offer.sku==sku,"stored cosmetic catalogue key mismatch");
            offers.push(offer);
        }
        CosmeticLedger::new(offers.iter().cloned()).map_err(commerce_error)?;
        Ok(offers)
    }

    /// Atomically apply one already provider-verified event. The provider
    /// token must be normalized by the trusted edge before calling this API.
    pub async fn apply_verified_cosmetic_event(&self,event:&VerifiedEvent)->anyhow::Result<Outcome> {
        let (token,account,sku)=event.identity();
        let account_id=i64::try_from(account.0)?;
        let mut tx=self.pool.begin().await?;
        let exists:bool=sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM accounts WHERE id=$1)")
            .bind(account_id).fetch_one(&mut *tx).await?;
        anyhow::ensure!(exists,"cosmetic account does not exist");
        let definition:String=sqlx::query_scalar("SELECT definition FROM cosmetic_offers WHERE sku=$1")
            .bind(sku).fetch_one(&mut *tx).await?;
        let offer:Offer=serde_json::from_str(&definition)?;
        anyhow::ensure!(offer.sku==sku,"stored cosmetic catalogue key mismatch");
        if !matches!(event,VerifiedEvent::Subscription{..}) {
            let mut initial=CosmeticLedger::new([offer.clone()]).map_err(commerce_error)?;
            let result=event.apply(&mut initial).map_err(commerce_error)?;
            let snapshot=initial.snapshot(token).ok_or_else(||anyhow::anyhow!("missing cosmetic state"))?;
            let inserted=sqlx::query("INSERT INTO cosmetic_transactions(provider,transaction_id,account_id,sku,state)
                VALUES($1,$2,$3,$4,$5) ON CONFLICT(provider,transaction_id) DO NOTHING")
                .bind(&token.provider).bind(&token.id).bind(account_id).bind(sku)
                .bind(serde_json::to_string(&snapshot)?).execute(&mut *tx).await?;
            if inserted.rows_affected()==1 {
                tx.commit().await?;
                return Ok(result);
            }
        }
        let row=sqlx::query("SELECT account_id,sku,state FROM cosmetic_transactions
            WHERE provider=$1 AND transaction_id=$2 FOR UPDATE")
            .bind(&token.provider).bind(&token.id).fetch_one(&mut *tx).await?;
        let stored_account:i64=row.try_get("account_id")?;
        let stored_sku:String=row.try_get("sku")?;
        anyhow::ensure!(stored_account==account_id && stored_sku==sku,"conflicting cosmetic transaction");
        let state:String=row.try_get("state")?;
        let snapshot:TransactionSnapshot=serde_json::from_str(&state)?;
        let purchase=snapshot.purchase();
        anyhow::ensure!(&purchase.transaction==token && purchase.account==account && purchase.sku==sku,
            "stored cosmetic transaction key mismatch");
        let mut ledger=CosmeticLedger::new([offer]).map_err(commerce_error)?;
        ledger.restore(snapshot).map_err(commerce_error)?;
        let result=event.apply(&mut ledger).map_err(commerce_error)?;
        let next=ledger.snapshot(token).ok_or_else(||anyhow::anyhow!("missing cosmetic state"))?;
        let updated=serde_json::to_string(&next)?;
        if updated!=state {
            sqlx::query("UPDATE cosmetic_transactions SET state=$3 WHERE provider=$1 AND transaction_id=$2")
                .bind(&token.provider).bind(&token.id).bind(updated).execute(&mut *tx).await?;
        }
        tx.commit().await?;
        Ok(result)
    }

    /// Restore current grants from durable rows, scoped to one account.
    /// No power, items, Yang or character stats are read or written here.
    pub async fn cosmetic_appearances(&self,account:AccountId,now:u64)->anyhow::Result<Vec<Grant>> {
        let rows=sqlx::query("SELECT t.provider,t.transaction_id,t.sku,t.state,o.definition
            FROM cosmetic_transactions t JOIN cosmetic_offers o ON o.sku=t.sku
            JOIN accounts a ON a.id=t.account_id WHERE t.account_id=$1")
            .bind(i64::try_from(account.0)?).fetch_all(&self.pool).await?;
        let mut offers=std::collections::BTreeMap::new();
        let mut snapshots=Vec::new();
        for row in rows {
            let sku:String=row.try_get("sku")?;
            let definition:String=row.try_get("definition")?;
            let offer:Offer=serde_json::from_str(&definition)?;
            anyhow::ensure!(offer.sku==sku,"stored cosmetic catalogue key mismatch");
            offers.insert(sku.clone(),offer);
            let state:String=row.try_get("state")?;
            let snapshot:TransactionSnapshot=serde_json::from_str(&state)?;
            let p=snapshot.purchase();
            let provider:String=row.try_get("provider")?;
            let id:String=row.try_get("transaction_id")?;
            anyhow::ensure!(p.account==account && p.sku==sku &&
                p.transaction.provider==provider && p.transaction.id==id,"stored cosmetic transaction key mismatch");
            snapshots.push(snapshot);
        }
        let mut ledger=CosmeticLedger::new(offers.into_values()).map_err(commerce_error)?;
        for snapshot in snapshots { ledger.restore(snapshot).map_err(commerce_error)?; }
        Ok(ledger.appearances(account,now).into_iter().cloned().collect())
    }
}
''')
tests="crates/m2-server/tests/storage.rs"
patch(tests,"[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]",
            "[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]")
patch(tests,"[6, 7, 8, 9, 10, 11, 12, 13]","[6, 7, 8, 9, 10, 11, 12, 13, 14, 15]")
with (workspace/tests).open("a") as out:
    out.write(r'''

#[test]
fn kos_cosmetic_postgres_restart_and_concurrent_replay() {
    use m2_server_core::cosmetics::*;
    let harness=Harness::new();
    let Some(schema)=Schema::create(&harness) else { return; };
    let store=harness.postgres(&schema);
    let account=|subject:&str|match harness.runtime.block_on(store.handle(StoreRequest::IdentityLogin{
        provider:"example".into(),issuer:ISSUER.into(),subject:subject.into()
    })) {
        StoreAnswer::LoginChecked(result)=>result.unwrap().id,
        other=>panic!("{other:?}"),
    };
    let alice=account("cosmetic-alice");
    let bob=account("cosmetic-bob");
    let offer=Offer{sku:"costume.a".into(),recurring:false,
        grants:vec![Grant{appearance:"costume.red".into(),kind:Cosmetic::Costume}]};
    let vip=Offer{sku:"vip.a".into(),recurring:true,
        grants:vec![Grant{appearance:"vip.badge".into(),kind:Cosmetic::SocialVip}]};
    let purchase=Purchase{transaction:Transaction{provider:"test".into(),id:"test-1".into()},
        account:alice,sku:offer.sku.clone(),term:Term::Permanent};
    let sub=Purchase{transaction:Transaction{provider:"test".into(),id:"test-2".into()},
        account:alice,sku:vip.sku.clone(),term:Term::Until(100)};
    let tombstone=Purchase{transaction:Transaction{provider:"test".into(),id:"test-3".into()},..purchase.clone()};
    harness.runtime.block_on(async{
        let first=PgStore::connect_with(schema.options()).await.unwrap();
        first.register_cosmetic_offer(offer.clone()).await.unwrap();
        first.register_cosmetic_offer(offer.clone()).await.unwrap();
        let mut changed=offer.clone(); changed.grants[0].appearance="costume.blue".into();
        assert!(first.register_cosmetic_offer(changed).await.is_err());
        first.register_cosmetic_offer(vip.clone()).await.unwrap();
        assert!(first.cosmetic_storefront().await.unwrap().is_empty());
        assert!(first.set_cosmetic_offer_visible("missing",true).await.is_err());
        first.set_cosmetic_offer_visible(&vip.sku,true).await.unwrap();
        first.set_cosmetic_offer_visible(&offer.sku,true).await.unwrap();
        first.set_cosmetic_offer_visible(&offer.sku,true).await.unwrap();
        assert_eq!(first.cosmetic_storefront().await.unwrap(),vec![offer.clone(),vip.clone()]);
        let event=VerifiedEvent::Purchase(purchase.clone());
        let second=PgStore::connect_with(schema.options()).await.unwrap();
        let (a,b)=tokio::join!(first.apply_verified_cosmetic_event(&event),
            second.apply_verified_cosmetic_event(&event));
        let (a,b)=(a.unwrap(),b.unwrap());
        assert!(matches!((a,b),(Outcome::Applied,Outcome::AlreadyApplied)|(Outcome::AlreadyApplied,Outcome::Applied)));
        let mut stolen=purchase.clone();stolen.account=bob;
        assert!(second.apply_verified_cosmetic_event(&VerifiedEvent::Purchase(stolen)).await.is_err());
        first.apply_verified_cosmetic_event(&VerifiedEvent::Purchase(sub.clone())).await.unwrap();
        first.apply_verified_cosmetic_event(&VerifiedEvent::Subscription{
            transaction:sub.transaction.clone(),account:alice,sku:sub.sku.clone(),revision:1,
            access:SubscriptionAccess::Until(200)}).await.unwrap();
        first.apply_verified_cosmetic_event(&VerifiedEvent::Refund(tombstone.clone())).await.unwrap();
        first.set_cosmetic_offer_visible(&offer.sku,false).await.unwrap();
        first.close().await;second.close().await;

        let reopened=PgStore::connect_with(schema.options()).await.unwrap();
        assert_eq!(reopened.cosmetic_storefront().await.unwrap(),vec![vip.clone()]);
        assert_eq!(reopened.cosmetic_appearances(alice,150).await.unwrap().len(),2);
        assert!(reopened.cosmetic_appearances(bob,150).await.unwrap().is_empty());
        assert_eq!(reopened.apply_verified_cosmetic_event(&VerifiedEvent::Purchase(tombstone)).await.unwrap(),
            Outcome::RefundedBeforeGrant);
        reopened.apply_verified_cosmetic_event(&VerifiedEvent::Refund(purchase.clone())).await.unwrap();
        reopened.apply_verified_cosmetic_event(&VerifiedEvent::Subscription{
            transaction:sub.transaction.clone(),account:alice,sku:sub.sku.clone(),revision:2,
            access:SubscriptionAccess::Suspended}).await.unwrap();
        reopened.close().await;
        let again=PgStore::connect_with(schema.options()).await.unwrap();
        assert!(again.cosmetic_appearances(alice,150).await.unwrap().is_empty());
        assert_eq!(again.apply_verified_cosmetic_event(&VerifiedEvent::Subscription{
            transaction:sub.transaction.clone(),account:alice,sku:sub.sku.clone(),revision:1,
            access:SubscriptionAccess::Until(300)}).await.unwrap(),Outcome::StaleRevision);
        assert!(again.cosmetic_appearances(alice,150).await.unwrap().is_empty());
        again.close().await;
        store.close().await;
    });
    schema.drop(&harness);
    println!("KOS_COSMETIC_POSTGRES_RESTART_CONCURRENT_PASS");
    println!("KOS_COSMETIC_STOREFRONT_VISIBILITY_PASS");
}
''')
