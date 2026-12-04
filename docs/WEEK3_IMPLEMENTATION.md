# Week 3 - Implementation Report

## Overview
Week 3 delivers three improvements:
- D1: gRPC telemetry replay protection.
- D2: End-to-end agent execution persistence and API exposure.
- D3: Automatic smart-contract deployment with Docker Compose.

## D1 - gRPC Replay Protection
The gRPC service rejects duplicate telemetry measurements.
A duplicate is identified by node, metric type and timestamp.

Tests verify:
- Repeated packets in the same stream are rejected.
- Repeated packets in later streams are rejected.
- Different metrics at the same timestamp are accepted.

## D2 - Agent Execution Persistence
End-to-end tests verify:
- Automatic agent execution following an anomaly alert.
- Persistence of the agent execution and its OnChainZKReceipt.
- Retrieval through REST and GraphQL.
- Reuse of the same execution record when the same thread is rerun.

REST endpoint: `/api/v1/agent-runs/{execution_id}/`

## D3 - Automatic Contract Deployment
Docker Compose orchestrates:
1. Anvil starts the local EVM.
2. The deployment service waits for Anvil health.
3. The Solidity contract is deployed or an existing deployment is reused.
4. The contract address is written to `/shared/contract.env`.
5. The `contract-artifacts` volume shares the address with gRPC.
6. gRPC starts after successful deployment.

Configuration:
- `AGENT_PRIVATE_KEY`: deployer key stored in local `.env`.
- `WEB3_RPC_URL`: internal Anvil RPC endpoint.
- `CONTRACT_ADDRESS`: deployed contract address shared with gRPC.

Never commit `.env` or private keys to Git.

## Verification
Start the environment with:

`docker compose up -d --build`

Verify services:

`docker compose ps -a`

Verify deployment logs:

`docker compose logs --tail 100 deploy-contract`

Verify gRPC logs:

`docker compose logs --tail 60 grpc`

The expected Anvil chain ID is `31337`.

## Test Results
- Solidity contract tests: 6 passed.
- Django application tests: 166 passed.
- Docker Compose configuration: valid.
- Deployment service: exited successfully.
- Anvil: healthy.
- gRPC: running and connected to Anvil.
- Contract bytecode: verified.

## Idempotent Settlement
The Web3 client checks whether a commitment has already been anchored.
If it exists, the existing transaction receipt is reused instead of
submitting a duplicate transaction.

## Security
- Keep private keys and secrets outside Git.
- Anvil is intended for local development and testing.
- Do not store sensitive personal or location data in cleartext on the blockchain.

## Week 3 Commits
- `947445a` - gRPC replay protection.
- `f695013` - end-to-end agent persistence and API reads.
- `23715d9` - automatic smart-contract deployment with Docker Compose.
