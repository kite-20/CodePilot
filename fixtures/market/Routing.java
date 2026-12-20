final class Routing {
    static String choose(boolean chilled, boolean large) {
        if (large) return Sections.bulk();
        return chilled ? Sections.cold() : Sections.shelf();
    }
}
