import java.util.*;

public final class EquipmentRegression {
    public static void main(String[] args) {
        Object actual0 = Equipment.transition("BROKEN", "back");
        if (!Objects.equals(actual0, "BROKEN")) {
            throw new AssertionError("Equipment case 0: expected " + "BROKEN" + ", got " + actual0);
        }
        Object actual1 = Equipment.transition("OUT", "take");
        if (!Objects.equals(actual1, "OUT")) {
            throw new AssertionError("Equipment case 1: expected " + "OUT" + ", got " + actual1);
        }
        Object actual2 = Equipment.transition("OUT", "back");
        if (!Objects.equals(actual2, "READY")) {
            throw new AssertionError("Equipment case 2: expected " + "READY" + ", got " + actual2);
        }
        Object actual3 = Equipment.transition("READY", "take");
        if (!Objects.equals(actual3, "OUT")) {
            throw new AssertionError("Equipment case 3: expected " + "OUT" + ", got " + actual3);
        }
        Object actual4 = Equipment.transition("OUT", "wait");
        if (!Objects.equals(actual4, "OUT")) {
            throw new AssertionError("Equipment case 4: expected " + "OUT" + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
