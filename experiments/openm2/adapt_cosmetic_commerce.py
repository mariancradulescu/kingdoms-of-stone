#!/usr/bin/env python3
"""Native, deterministic cosmetic commerce foundation; no live billing or gameplay items."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"crates/m2-server-core/src"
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

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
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
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Term { Permanent, Until(u64) }

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Offer {
    pub sku: String,
    pub appearance: String,
    pub kind: Cosmetic,
    pub recurring: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refusal {
    InvalidCatalog,
    InvalidIdentity,
    UnknownOffer,
    InvalidTerm,
    ConflictingTransaction,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Outcome { Applied, AlreadyApplied, RefundedBeforeGrant }

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Transaction {
    pub provider: String,
    pub id: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Purchase {
    pub transaction: Transaction,
    pub account: AccountId,
    pub sku: String,
    pub term: Term,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct Entry {
    purchase: Purchase,
    refunded: bool,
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
        for offer in offers {
            if !valid_key(&offer.sku,96) || !valid_key(&offer.appearance,96)
                || offer.recurring != (offer.kind==Cosmetic::SocialVip)
                || ledger.catalog.contains_key(&offer.sku) {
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
        self.entries.insert(p.transaction.clone(),Entry{purchase:p,refunded:false});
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
            self.entries.insert(p.transaction.clone(),Entry{purchase:p,refunded:true});
        }
        Ok(Outcome::Applied)
    }

    /// Account-bound cosmetic SKUs only, deduplicated and sorted. Renewals
    /// and independent purchases remain valid if another purchase is refunded.
    pub fn owned(&self,account:AccountId,now:u64) -> Vec<&Offer> {
        let mut owned=BTreeMap::new();
        for entry in self.entries.values().filter(|e| !e.refunded && e.purchase.account==account) {
            if matches!(entry.purchase.term,Term::Until(end) if now>=end) { continue; }
            if let Some(offer)=self.catalog.get(&entry.purchase.sku) {
                owned.insert(&offer.sku,offer);
            }
        }
        owned.into_values().collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn offer(sku:&str,kind:Cosmetic)->Offer {
        Offer{sku:sku.into(),appearance:format!("appearance.{sku}"),kind,recurring:kind==Cosmetic::SocialVip}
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
        println!("KOS_NATIVE_COSMETIC_COMMERCE_PASS");
        Ok(())
    }
}
''')
