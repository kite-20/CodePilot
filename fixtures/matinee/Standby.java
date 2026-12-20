final class Standby {
    static int group(int ticket) {
        return Checkin.assign(ticket);
    }
}
