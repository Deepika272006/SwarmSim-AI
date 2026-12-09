
window.SwarmCameraAPI = (() => {

    async function request(path) {
        const response = await fetch(path, {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error(
                "HTTP " + response.status
            );
        }

        return response.json();
    }

    function asList(data) {
        if (Array.isArray(data)) return data;
        return data.missions || data.records || [];
    }

    async function get(path) {

        if (path === "/api/missions") {

            const responses = await Promise.allSettled([
                request("/api/missions"),
                request("/api/history")
            ]);

            const records = new Map();

            if (responses[1].status === "fulfilled") {
                for (const record of asList(
                    responses[1].value
                )) {
                    records.set(record.mission_id, {
                        ...record,
                        archived: true
                    });
                }
            }

            if (responses[0].status === "fulfilled") {
                for (const record of asList(
                    responses[0].value
                )) {
                    records.set(record.mission_id, {
                        ...record,
                        archived: false
                    });
                }
            }

            if (responses.every(
                r => r.status === "rejected"
            )) {
                throw new Error(
                    "Mission services unavailable"
                );
            }

            return Array.from(records.values());
        }

        if (path.startsWith("/api/missions/")) {

            try {
                return await request(path);
            } catch (error) {

                const id = path.slice(
                    "/api/missions/".length
                );

                const record = await request(
                    "/api/history/" + id
                );

                return {
                    ...record,
                    archived: true
                };
            }
        }

        return request(path);
    }

    return {get};

})();
