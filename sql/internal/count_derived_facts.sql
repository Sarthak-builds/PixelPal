select count(*) from facts where trust_tier != 'user' and expired_at is null;
