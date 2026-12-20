final class Equipment {
    static String transition(String state, String action) {
        if (state.equals("READY") && action.equals("take")) return "OUT";
        if (action.equals("back")) return "READY";
        return state;
    }
}
