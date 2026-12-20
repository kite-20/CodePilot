final class Nameplate {
    static String label(String nick, String registered) {
        if (nick != null && !nick.isEmpty()) return nick.strip();
        return registered == null || registered.isBlank() ? "Guest" : registered.strip();
    }
}
