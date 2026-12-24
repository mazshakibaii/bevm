// SPDX-License-Identifier: UNLICENSED
// Synthetic benchmark contracts for #51. Unaudited, never deploy.
pragma solidity 0.8.39;

contract Token {
    string public constant name = "Synthetic Token";
    string public constant symbol = "SYN";
    uint8 public constant decimals = 18;

    uint256 public totalSupply;                                        // slot 0
    mapping(address => uint256) public balanceOf;                      // slot 1
    mapping(address => mapping(address => uint256)) public allowance;  // slot 2

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);

    error InvalidReceiver(address to);
    error InsufficientBalance(address from, uint256 has, uint256 needs);
    error InsufficientAllowance(address spender, uint256 has, uint256 needs);

    function approve(address spender, uint256 value) external returns (bool) {
        allowance[msg.sender][spender] = value;
        emit Approval(msg.sender, spender, value);
        return true;
    }

    function transfer(address to, uint256 value) external returns (bool) {
        _transfer(msg.sender, to, value);
        return true;
    }

    function transferFrom(address from, address to, uint256 value) external returns (bool) {
        uint256 allowed = allowance[from][msg.sender];
        if (allowed != type(uint256).max) {
            if (allowed < value) revert InsufficientAllowance(msg.sender, allowed, value);
            unchecked { allowance[from][msg.sender] = allowed - value; }
        }
        _transfer(from, to, value);
        return true;
    }

    function _transfer(address from, address to, uint256 value) private {
        if (to == address(0)) revert InvalidReceiver(to);
        uint256 has = balanceOf[from];
        if (has < value) revert InsufficientBalance(from, has, value);
        // The sum of balances is totalSupply, so the addition cannot overflow.
        unchecked {
            balanceOf[from] = has - value;
            balanceOf[to] += value;
        }
        emit Transfer(from, to, value);
    }
}

/// Constant product with a 0.3% input fee. Liquidity is part of the prestate, so there are no LP shares.
contract Pool {
    Token public token0;                // slot 0
    Token public token1;                // slot 1
    uint112 public reserve0;            // slot 2, low 112 bits
    uint112 public reserve1;            // slot 2, next 112 bits
    uint32 public blockTimestampLast;   // slot 2, high 32 bits
    uint256 private unlocked;           // slot 3, 1 when idle

    event Sync(uint112 reserve0, uint112 reserve1);
    event Swap(address indexed sender, uint256 amount0In, uint256 amount1In, uint256 amount0Out, uint256 amount1Out, address indexed to);

    error Locked();
    error Expired();
    error ZeroInput();
    error Slippage(uint256 out, uint256 minimum);
    error TransferFailed();
    error Invariant();
    error ReserveOverflow();

    function swapExactIn(bool zeroForOne, uint256 amountIn, uint256 minOut, address to, uint256 deadline)
        external returns (uint256 amountOut)
    {
        if (unlocked != 1) revert Locked();
        unlocked = 0;
        if (block.timestamp > deadline) revert Expired();
        if (amountIn == 0) revert ZeroInput();

        (uint256 r0, uint256 r1) = (reserve0, reserve1);
        amountOut = zeroForOne ? _quote(amountIn, r0, r1) : _quote(amountIn, r1, r0);
        if (amountOut < minOut) revert Slippage(amountOut, minOut);

        (Token tokenIn, Token tokenOut) = zeroForOne ? (token0, token1) : (token1, token0);
        if (!tokenIn.transferFrom(msg.sender, address(this), amountIn)) revert TransferFailed();
        if (!tokenOut.transfer(to, amountOut)) revert TransferFailed();

        if (zeroForOne) {
            _update(tokenIn.balanceOf(address(this)), tokenOut.balanceOf(address(this)), amountIn, 0, r0 * r1);
            emit Swap(msg.sender, amountIn, 0, 0, amountOut, to);
        } else {
            _update(tokenOut.balanceOf(address(this)), tokenIn.balanceOf(address(this)), 0, amountIn, r0 * r1);
            emit Swap(msg.sender, 0, amountIn, amountOut, 0, to);
        }
        unlocked = 1;
    }

    function _quote(uint256 amountIn, uint256 reserveIn, uint256 reserveOut) private pure returns (uint256) {
        uint256 withFee = amountIn * 997;
        return withFee * reserveOut / (reserveIn * 1000 + withFee);
    }

    /// Check the product net of the fee, then store the measured balances.
    function _update(uint256 b0, uint256 b1, uint256 in0, uint256 in1, uint256 k) private {
        if (b0 > type(uint112).max || b1 > type(uint112).max) revert ReserveOverflow();
        if ((b0 * 1000 - in0 * 3) * (b1 * 1000 - in1 * 3) < k * 1e6) revert Invariant();
        reserve0 = uint112(b0);
        reserve1 = uint112(b1);
        blockTimestampLast = uint32(block.timestamp);
        emit Sync(uint112(b0), uint112(b1));
    }
}
