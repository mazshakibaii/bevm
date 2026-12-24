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
      caption="The transaction and call layers also read and update State directly. The dashed backend supplies precompile answers from outside the library."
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
        <Connector kind="fork" />
        <div className="ao-split">
          <Node note="Frame.step defines each instruction. The fast path handles frequently used instructions.">
            Frame interpreter
          </Node>
          <Node note="Native dispatch identifies precompile targets and asks for a matching answer.">
            Precompile interface
          </Node>
        </div>
        <Connector kind="parallel" />
        <div className="ao-split">
          <Node note="Accounts, storage, transient storage, logs, refund and warm sets, with a journal that undoes them.">
            State
          </Node>
          <Node tone="dashed" note="Answers from outside Blood. The replay uses a Rust program and the standalone program links native libraries.">
            Native backend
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
        <Node tone="coral" note="Are reads available or known absent, are features implemented and are engine limits respected?">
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
      caption="The first two steps happen before transaction execution. Blood decodes. Python recovers the signers in the replay, and a linked library does in the standalone program. A decoding or validation failure stops the sequence before tx_transition."
    >
      <div className="ao-flow">
        <Node note="Legacy and types 1 to 4. Chain ID 1 unless set">Signed transaction bytes</Node>
        <Connector />
        <Node tone="dashed" note="eth_tx checks the encoding. The host recovers the sender and each set-code authority.">
          Decode and recover
        </Node>
        <Connector />
        <Node note="Check nonce, funds, fees, intrinsic gas, gas cap, blobs and authorisations. Return a TxPlan or stop with TxInvalid or TxUnsupported.">
          tx_validate
        </Node>
        <Connector />
        <Node tone="coral" note="Charge the sender, warm addresses, apply delegations, run the root frame, refund, pay the beneficiary, delete emptied accounts.">
          tx_transition
        </Node>
        <Connector kind="fork" />
        <div className="ao-split">
          <Node note="success, gas_used, output and logs. The state holds the result.">Receipt</Node>
          <Node note="TxUnsupported. Roll back the attempted transaction.">Failure</Node>
        </div>
      </div>
    </Figure>
  );
}

export function CallFlow() {
  return (
    <Figure
      title="One nested call, from the opcode to the flag on the stack"
      caption="A call can also fail before a child frame starts, for example when it lacks funds. An Unsupported halt stops the whole run and rolls back its changes."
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
          <Node tone="dashed" note="An answer from the backend, or a pending request that ends the run.">Precompile address</Node>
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
