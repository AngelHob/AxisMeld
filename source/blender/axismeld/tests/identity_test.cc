/* SPDX-FileCopyrightText: 2026 AxisMeld contributors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "AXM_identity.hh"
#include "testing/testing.h"

namespace blender::axismeld::tests {

TEST(axismeld_identity, ProductConstants)
{
  EXPECT_EQ(product_name(), "AxisMeld");
  EXPECT_THAT(std::string(project_version()), testing::MatchesRegex("[0-9]+[.][0-9]+[.][0-9]+"));
}

TEST(axismeld_identity, CombinedVersionLine)
{
  EXPECT_EQ(version_line("5.3.0 Alpha"),
            "AxisMeld " + std::string(project_version()) + " (based on Blender 5.3.0 Alpha)");
}

}  // namespace blender::axismeld::tests
