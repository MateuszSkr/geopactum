import Dexie from 'dexie';

// IndexedDB storage for round history using Dexie
export const db = new Dexie('StrategiaDB');

db.version(2).stores({
    history: 'roundNumber'
});

export const getRoundData = async (roundId) => {
    try {
        const round = await db.history.get(roundId);
        if (round) {
            return round.data;
        }
        return null;
    } catch (error) {
        console.error("Error retrieving round data:", error);
        return null;
    }
};

export const saveRoundToHistory = async (roundNumber, playersData, regionsData, eliminatedPlayers = []) => {
    return await db.history.put({
        roundNumber: roundNumber,
        data: {
            playersData: playersData,
            regionsData: regionsData,
            eliminatedPlayers: eliminatedPlayers
        },
        timestamp: Date.now()
    });
};

export const getAllRoundsData = async () => {
    try {
        const rounds = await db.history.toArray();
        return rounds;
    } catch (error) {
        console.error("Błąd podczas pobierania wszystkich rund:", error);
        return [];
    }
};