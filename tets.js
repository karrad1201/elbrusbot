const express = require('express');
const app = express();
const port = 8841;

app.get('/app-auth', (req, res) => {
    /**
     * Перенаправляет на deep link или показывает инструкцию
     */
    const token = req.query.token;
    const deepLink = `elbrusvpn://auth?token=${token}`;
    console.log(deepLink);

    res.redirect(deepLink);
});

app.listen(port, () => {
    console.log(`Server running on port ${port}`);
});