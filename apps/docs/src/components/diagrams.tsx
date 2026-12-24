import { useId, type ReactNode } from 'react';

/** A labelled figure. Diagrams are built from text so they reflow and stay legible on a phone. */
function Figure({
  title,
  caption,
  children,
}: {
  title: string;
  caption?: ReactNode;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <figure className="ao-fig not-prose" role="group" aria-labelledby={id}>
      <p className="ao-fig-title" id={id}>
        {title}
      </p>
      {children}
      {caption ? <figcaption>{caption}</figcaption> : null}
    </figure>
  );
}

function Node({ children, tone, note }: { children: ReactNode; tone?: string; note?: ReactNode }) {
  return (
    <div className={'ao-node' + (tone ? ' ao-node-' + tone : '')}>
      <strong>{children}</strong>
      {note ? <span>{note}</span> : null}
    </div>
  );
}

function Connector({ kind = 'straight' }: { kind?: 'straight' | 'fork' | 'parallel' | 'join' }) {
  const pointsToTwo = kind === 'fork' || kind === 'parallel';
  return (
    <div className={`ao-connector ao-connector-${kind}`} aria-hidden="true">
      {kind !== 'parallel' && (
        <span className={`ao-wire ao-wire-center${pointsToTwo ? '' : ' ao-wire-arrow'}`} />
      )}
      {kind !== 'straight' && (
        <>
          <span className={`ao-wire ao-wire-left${pointsToTwo ? ' ao-wire-arrow' : ''}`} />
          <span className={`ao-wire ao-wire-right${pointsToTwo ? ' ao-wire-arrow' : ''}`} />
        </>
      )}
    </div>
  );
}

export function LayerMap() {
  return (
    <Figure
      title="Layers of the library and what crosses each boundary"
      caption="The host is your code. The four solid boxes below it are Blood code in core/bevm. The dashed box is outside Blood, and without it every precompile call is unsupported."
    >
      <div className="ao-flow">
        <Node note="Supplies the prestate, the block environment and a decoded transaction with its recovered sender. Owns storage, ordering and networking.">
          Host application
        </Node>
        <Connector />
        <Node tone="coral" note="tx_validate decides acceptance and price. tx_transition pays, runs, refunds and cleans up. tx_apply does both.">
          Transaction layer
        </Node>
        <Connector />
        <Node note="execute_calls runs the root frame and every CALL and CREATE below it, each inside its own checkpoint, to depth 1024.">
          Call layer
        </Node>
        <Connector />
        <Node note="Frame.step defines each instruction. The fast path in run.blood repeats the common ones and refuses the rest.">
          Frame interpreter
        </Node>
        <Connector kind="fork" />
        <div className="ao-split">
          <Node note="Accounts, storage, transient storage, logs, refund and warm sets, with a journal that undoes them.">
            State
          </Node>
          <Node tone="dashed" note="Precompile answers from a backend outside Blood. The replay uses a Rust program.">
            Native
          </Node>
        </div>
      </div>
    </Figure>
  );
}

export function OutcomeMap() {
  return (
    <Figure
      title="Results and refusals stay on separate tracks"
      caption="The dashed track is the engine declining to judge. It is never scored as a pass and never reported as an Ethereum rejection or a revert."
    >
      <div className="ao-flow">
        <Node note="A transaction or frame with its environment and prestate">Input</Node>
        <Connector />
        <Node tone="coral" note="Is every account and slot it reads listed, is the feature implemented and are the engine limits respected?">
          Can the engine judge it?
        </Node>
        <Connector kind="fork" />
        <div className="ao-split">
          <Node note="Apply the Osaka rules">Yes · run it</Node>
          <Node tone="dashed" note="Stop and undo every change">No · stop</Node>
        </div>
        <Connector kind="parallel" />
        <div className="ao-split">
          <Node note="Accepted with success, revert or exceptional halt. Or rejected as invalid, with the reason.">
            An Ethereum result
          </Node>
          <Node tone="dashed" note="Missing prestate, a precompile without a backend, a blob network wrapper or an engine limit.">
            unsupported
          </Node>
        </div>
      </div>
    </Figure>
  );
}

export function TransactionFlow() {
  return (
    <Figure
      title="From signed bytes to a receipt or a refusal"
      caption="The first two steps happen before the engine. In the replay a Blood program decodes and Python recovers the signers."
    >
      <div className="ao-flow">
        <Node note="Legacy and types 1 to 4, chain ID 1">Signed transaction bytes</Node>
        <Connector />
        <Node tone="dashed" note="eth_tx checks the encoding. The host recovers the sender and each set-code authority.">
          Decode and recover
        </Node>
        <Connector />
        <Node note="Nonce, balance, fees, intrinsic gas, the gas cap, blobs and authorisations. Reads the state and changes nothing.">
          tx_validate
        </Node>
        <Connector />
        <Node tone="coral" note="Charge the sender, warm addresses, apply delegations, run the root frame, refund, pay the beneficiary, delete emptied accounts.">
          tx_transition
        </Node>
        <Connector kind="fork" />
        <div className="ao-split">
          <Node note="success, gas_used, output and logs. The state holds the result.">Receipt</Node>
          <Node note="TxInvalid with the EELS name, or TxUnsupported. The state is as before.">Failure</Node>
        </div>
      </div>
    </Figure>
  );
}

export function CallFlow() {
  return (
    <Figure
      title="One nested call, from the opcode to the flag on the stack"
      caption="An Unsupported halt takes neither final branch. It stops the whole run, undoes every change and leaves no gas or output."
    >
      <div className="ao-flow">
        <Node note="CALL, CALLCODE, DELEGATECALL or STATICCALL in the running frame">Call opcode</Node>
        <Connector />
        <Node note="Access charge, memory, the 63/64 rule and any stipend. Then a checkpoint and the value transfer.">
          Pay, checkpoint, move value
        </Node>
        <Connector kind="fork" />
        <div className="ao-split">
          <Node note="A new frame one level deeper. The caller is suspended.">Contract code</Node>
          <Node tone="dashed" note="An answer from Native, or a pending request that ends the run.">Precompile address</Node>
        </div>
        <Connector kind="join" />
        <Node tone="coral" note="The halt decides what happens to the checkpoint">Callee ends</Node>
        <Connector kind="fork" />
        <div className="ao-split">
          <Node note="Release the checkpoint, copy the output, push 1">STOP or RETURN</Node>
          <Node note="Roll back, value transfer included. Push 0. Only REVERT returns gas and data.">Any other EVM halt</Node>
        </div>
      </div>
    </Figure>
  );
}
