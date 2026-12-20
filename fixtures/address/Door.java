final class Door {
    static String render(String[] parts) {
        if (parts.length != 3) return "Invalid";
        return parts[2].isEmpty() ? "Lobby" : parts[2];
    }
}
