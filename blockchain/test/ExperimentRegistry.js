const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("ExperimentRegistry", function () {
  it("registers and verifies experiment hashes", async function () {
    const Factory = await ethers.getContractFactory("ExperimentRegistry");
    const registry = await Factory.deploy();
    const hashes = ["code", "data", "config", "report"].map(x => ethers.keccak256(ethers.toUtf8Bytes(x)));
    await registry.registerExperiment(...hashes, 1);
    expect(await registry.verifyHashes(1, ...hashes)).to.equal(true);
    const changed = [...hashes];
    changed[0] = ethers.keccak256(ethers.toUtf8Bytes("modified-code"));
    expect(await registry.verifyHashes(1, ...changed)).to.equal(false);
  });

  it("rejects empty hashes", async function () {
    const Factory = await ethers.getContractFactory("ExperimentRegistry");
    const registry = await Factory.deploy();
    const zero = ethers.ZeroHash;
    const valid = ethers.keccak256(ethers.toUtf8Bytes("x"));
    await expect(registry.registerExperiment(zero, valid, valid, valid, 1))
      .to.be.revertedWithCustomError(registry, "EmptyHash");
  });
});

describe("ExperimentRegistry (reads)", function () {
  it("returns stored experiment and reverts for unknown ids", async function () {
    const [owner] = await ethers.getSigners();
    const Factory = await ethers.getContractFactory("ExperimentRegistry");
    const registry = await Factory.deploy();
    const h = ethers.keccak256(ethers.toUtf8Bytes("x"));
    await registry.registerExperiment(h, h, h, h, 2);
    const item = await registry.getExperiment(1);
    expect(item.researcher).to.equal(owner.address);
    expect(item.version).to.equal(2);
    await expect(registry.getExperiment(99)).to.be.revertedWithCustomError(registry, "ExperimentDoesNotExist");
  });
});
