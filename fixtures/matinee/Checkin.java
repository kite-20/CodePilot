final class Checkin {
    static int assign(int ticket) {
        int local = Numbering.offset(ticket);
        return Groups.index(local);
    }
}
