// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Stores content hashes for quantitative research experiments.
/// @dev Hash registration proves integrity after registration, not truth or model quality.
contract ExperimentRegistry {
    struct Experiment {
        address researcher;
        bytes32 codeHash;
        bytes32 datasetHash;
        bytes32 configHash;
        bytes32 reportHash;
        uint64 registeredAt;
        uint32 version;
    }

    uint256 public nextExperimentId = 1;
    mapping(uint256 => Experiment) private experiments;

    event ExperimentRegistered(
        uint256 indexed experimentId,
        address indexed researcher,
        bytes32 codeHash,
        bytes32 datasetHash,
        bytes32 configHash,
        bytes32 reportHash,
        uint32 version,
        uint64 registeredAt
    );

    error ExperimentDoesNotExist();
    error EmptyHash();

    function registerExperiment(
        bytes32 codeHash,
        bytes32 datasetHash,
        bytes32 configHash,
        bytes32 reportHash,
        uint32 version
    ) external returns (uint256 experimentId) {
        if (
            codeHash == bytes32(0) ||
            datasetHash == bytes32(0) ||
            configHash == bytes32(0) ||
            reportHash == bytes32(0)
        ) revert EmptyHash();

        experimentId = nextExperimentId++;
        uint64 timestamp = uint64(block.timestamp);

        experiments[experimentId] = Experiment({
            researcher: msg.sender,
            codeHash: codeHash,
            datasetHash: datasetHash,
            configHash: configHash,
            reportHash: reportHash,
            registeredAt: timestamp,
            version: version
        });

        emit ExperimentRegistered(
            experimentId, msg.sender, codeHash, datasetHash,
            configHash, reportHash, version, timestamp
        );
    }

    function getExperiment(uint256 experimentId)
        external view returns (Experiment memory)
    {
        Experiment memory item = experiments[experimentId];
        if (item.registeredAt == 0) revert ExperimentDoesNotExist();
        return item;
    }

    function verifyHashes(
        uint256 experimentId,
        bytes32 codeHash,
        bytes32 datasetHash,
        bytes32 configHash,
        bytes32 reportHash
    ) external view returns (bool) {
        Experiment memory item = experiments[experimentId];
        if (item.registeredAt == 0) revert ExperimentDoesNotExist();

        return item.codeHash == codeHash
            && item.datasetHash == datasetHash
            && item.configHash == configHash
            && item.reportHash == reportHash;
    }
}
