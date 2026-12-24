// SPDX-License-Identifier: MIT
// PROTOTYPE for S06. Synthetic assets only, unaudited, never deploy.
pragma solidity 0.8.39;

/// One register of record. Its deployer is the only issuer.
contract TestAsset {
    address public immutable issuer = msg.sender;
    uint8 public immutable decimals;
    uint256 public totalSupply;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    mapping(address => bool) public frozen;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
    event Freeze(address indexed account, bool frozen);

    error NotIssuer();
    error Frozen(address account);
    error InsufficientBalance(address account, uint256 has, uint256 needs);
    error InsufficientAllowance(address owner, uint256 has, uint256 needs);

    constructor(uint8 scale) { decimals = scale; }

    function mint(address to, uint256 value) external {
        if (msg.sender != issuer) revert NotIssuer();
        totalSupply += value;
        balanceOf[to] += value;
        emit Transfer(address(0), to, value);
    }

    function freeze(address account, bool on) external {
        if (msg.sender != issuer) revert NotIssuer();
        frozen[account] = on;
        emit Freeze(account, on);
    }

    function approve(address spender, uint256 value) external returns (bool) {
        allowance[msg.sender][spender] = value;
        emit Approval(msg.sender, spender, value);
        return true;
    }

    function transfer(address to, uint256 value) external returns (bool) {
        _move(msg.sender, to, value);
        return true;
    }

    function transferFrom(address from, address to, uint256 value) external returns (bool) {
        uint256 allowed = allowance[from][msg.sender];
        if (allowed < value) revert InsufficientAllowance(from, allowed, value);
        allowance[from][msg.sender] = allowed - value;
        _move(from, to, value);
        return true;
    }

    function _move(address from, address to, uint256 value) private {
        if (frozen[from]) revert Frozen(from);
        if (frozen[to]) revert Frozen(to);
        uint256 has = balanceOf[from];
        if (has < value) revert InsufficientBalance(from, has, value);
        balanceOf[from] = has - value;
        balanceOf[to] += value;
        emit Transfer(from, to, value);
    }
}

struct Instruction {
    bytes32 id;
    bytes32 matchId;
    bytes32 fillId;
    bytes32 domain;
    address buyer;
    address seller;
    address security;
    address cash;
    uint256 units;
    uint256 unitPence;
    bytes32 parent;
    uint256 policy;
    uint256 rules;
    uint256 expiry; // first tick at which settlement is refused
}

/// One allowlisted asset pair, one writer, gross fills only.
contract Dvp {
    enum Disposition { None, Settled, Rejected }
    struct Record { bytes32 terms; Disposition disposition; uint64 sequence; bytes reason; }

    address public immutable writer = msg.sender;
    bytes32 public immutable domain;
    TestAsset public immutable security;
    TestAsset public immutable cash;
    uint256 public constant POLICY = 1;
    uint256 public constant RULES = 1;

    bytes32 public head;
    uint64 public sequence;
    mapping(bytes32 => Record) private records;
    mapping(bytes32 => bytes32) public fillSettledBy;
    mapping(address => mapping(bytes32 => bool)) public granted;

    event Granted(address indexed party, bytes32 indexed terms, bool on);
    event Settled(bytes32 indexed id, bytes32 indexed fillId, bytes32 indexed terms,
                  uint64 sequence, uint256 units, uint256 pence, bytes32 head);
    event Rejected(bytes32 indexed id, bytes32 indexed terms, bytes reason);
    event Replayed(bytes32 indexed id, Disposition disposition, uint64 sequence);

    error NotWriter();
    error WrongDomain();
    error ZeroId();
    error IdConflict(bytes32 id);
    error StaleParent(bytes32 expected, bytes32 actual);
    error Expired(uint256 tick, uint256 expiry);
    error WrongPolicy();
    error WrongAsset();
    error NotGranted(address party);
    error InvalidAmount();
    error FillAlreadySettled(bytes32 fillId, bytes32 by);

    constructor(bytes32 domain_, bytes32 genesis, TestAsset security_, TestAsset cash_) {
        domain = domain_;
        head = genesis;
        security = security_;
        cash = cash_;
    }

    function termsOf(Instruction calldata i) public pure returns (bytes32) { return keccak256(abi.encode(i)); }

    function record(bytes32 id) external view returns (Record memory) { return records[id]; }

    /// A participant binds or revokes one exact instruction from its own account.
    function grant(bytes32 terms, bool on) external {
        granted[msg.sender][terms] = on;
        emit Granted(msg.sender, terms, on);
    }

    /// Both legs commit or the whole call reverts. A revert leaves the ID unused.
    function settle(Instruction calldata i) public returns (Disposition, uint64) {
        if (msg.sender != writer && msg.sender != address(this)) revert NotWriter();
        bytes32 terms = termsOf(i);
        Record storage prior = _prior(i, terms);
        if (prior.disposition != Disposition.None) {
            emit Replayed(i.id, prior.disposition, prior.sequence);
            return (prior.disposition, prior.sequence);
        }
        if (i.parent != head) revert StaleParent(i.parent, head);
        if (block.timestamp >= i.expiry) revert Expired(block.timestamp, i.expiry);
        if (i.policy != POLICY || i.rules != RULES) revert WrongPolicy();
        if (i.security != address(security) || i.cash != address(cash)) revert WrongAsset();
        if (i.units == 0 || i.unitPence == 0) revert InvalidAmount();
        if (!granted[i.buyer][terms]) revert NotGranted(i.buyer);
        if (!granted[i.seller][terms]) revert NotGranted(i.seller);
        if (fillSettledBy[i.fillId] != 0) revert FillAlreadySettled(i.fillId, fillSettledBy[i.fillId]);

        uint256 pence = i.units * i.unitPence;
        sequence += 1;
        head = keccak256(abi.encode(i.parent, i.id, terms, sequence));
        fillSettledBy[i.fillId] = i.id;
        records[i.id] = Record(terms, Disposition.Settled, sequence, "");
        require(security.transferFrom(i.seller, i.buyer, i.units));
        require(cash.transferFrom(i.buyer, i.seller, pence));
        emit Settled(i.id, i.fillId, terms, sequence, i.units, pence, head);
        return (Disposition.Settled, sequence);
    }

    /// Same transition, but an allowlisted business failure is recorded as terminal instead of reverting.
    /// Anything else, including a panic or empty returndata, propagates and leaves the ID unused.
    function attempt(Instruction calldata i) external returns (Disposition, uint64) {
        if (msg.sender != writer) revert NotWriter();
        bytes32 terms = termsOf(i);
        _prior(i, terms); // wrong domain and changed terms must never overwrite a record
        try this.settle(i) returns (Disposition d, uint64 s) {
            return (d, s);
        } catch (bytes memory reason) {
            if (!_terminal(reason)) assembly ("memory-safe") { revert(add(reason, 32), mload(reason)) }
            records[i.id] = Record(terms, Disposition.Rejected, 0, reason);
            emit Rejected(i.id, terms, reason);
            return (Disposition.Rejected, 0);
        }
    }

    /// Trusts the two pinned assets to report their own errors honestly.
    function _terminal(bytes memory reason) private pure returns (bool) {
        if (reason.length < 4) return false;
        bytes4 e = bytes4(reason);
        return e == StaleParent.selector || e == Expired.selector || e == NotGranted.selector
            || e == FillAlreadySettled.selector || e == TestAsset.Frozen.selector
            || e == TestAsset.InsufficientBalance.selector || e == TestAsset.InsufficientAllowance.selector;
    }

    function _prior(Instruction calldata i, bytes32 terms) private view returns (Record storage prior) {
        if (i.domain != domain) revert WrongDomain();
        // Zero means "absent" in fillSettledBy, so it can never name an instruction or a fill.
        if (i.id == 0 || i.fillId == 0) revert ZeroId();
        prior = records[i.id];
        if (prior.disposition != Disposition.None && prior.terms != terms) revert IdConflict(i.id);
    }
}

/// Test double. Reports failure without a reason, so the caller sees empty returndata.
contract MuteAsset {
    function transferFrom(address, address, uint256) external pure returns (bool) { return false; }
}
